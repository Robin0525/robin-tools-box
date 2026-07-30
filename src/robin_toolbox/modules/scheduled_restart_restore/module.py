from __future__ import annotations

from datetime import datetime, timedelta
import getpass
import os
from pathlib import Path
from xml.sax.saxutils import escape

RESTART_TASK = r"\Hermes Automation\Restart Every 3 Days"
RESTORE_TASK = r"\Hermes Automation\Restore Apps After Logon"

DEFAULT_CONFIG = {
    "interval_days": 3,
    "restart_time": "02:00",
    "warning_minutes": 5,
    "hermes_exe": "",
    "wechat_exe": "",
    "wechat_instances": 2,
    "click_login_button": True,
}


def calculate_trigger(now: datetime, restart_time: str, warning_minutes: int):
    hour, minute = (int(part) for part in restart_time.split(":"))
    actual = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if actual <= now:
        actual += timedelta(days=1)
    trigger = actual - timedelta(minutes=warning_minutes)
    if trigger <= now:
        trigger += timedelta(days=1)
    return trigger, trigger.strftime("%H:%M")


def build_restart_task_xml(boundary: datetime, interval_days: int, warning_seconds: int):
    return f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>ROBIN 工具箱：周期重启（含取消窗口）</Description><URI>{RESTART_TASK}</URI></RegistrationInfo>
  <Triggers><CalendarTrigger><StartBoundary>{boundary:%Y-%m-%dT%H:%M:%S}</StartBoundary><Enabled>true</Enabled><ScheduleByDay><DaysInterval>{interval_days}</DaysInterval></ScheduleByDay></CalendarTrigger></Triggers>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><StartWhenAvailable>false</StartWhenAvailable><WakeToRun>true</WakeToRun><Enabled>true</Enabled><ExecutionTimeLimit>PT10M</ExecutionTimeLimit></Settings>
  <Actions Context="Author"><Exec><Command>shutdown.exe</Command><Arguments>/g /t {warning_seconds}</Arguments></Exec></Actions>
</Task>'''


def build_restore_task_xml(script: Path, delay_seconds: int = 45, user_id: str | None = None):
    if not user_id:
        username = os.environ.get("USERNAME") or getpass.getuser()
        domain = os.environ.get("USERDOMAIN")
        user_id = f"{domain}\\{username}" if domain else username
    safe_user = escape(user_id)
    safe_script = escape(str(script))
    return f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>ROBIN 工具箱：用户登录后恢复应用</Description><URI>{RESTORE_TASK}</URI></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{safe_user}</UserId><Delay>PT{delay_seconds}S</Delay></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{safe_user}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><StartWhenAvailable>true</StartWhenAvailable><Enabled>true</Enabled><ExecutionTimeLimit>PT10M</ExecutionTimeLimit></Settings>
  <Actions Context="Author"><Exec><Command>powershell.exe</Command><Arguments>-NoProfile -NonInteractive -ExecutionPolicy Bypass -File &quot;{safe_script}&quot;</Arguments></Exec></Actions>
</Task>'''


def _ps_quote(value: str):
    return "'" + value.replace("'", "''") + "'"


def build_restore_script(config: dict):
    hermes = _ps_quote(config["hermes_exe"])
    wechat = _ps_quote(config["wechat_exe"])
    count = config["wechat_instances"]
    click = "$true" if config["click_login_button"] else "$false"
    return f'''$ErrorActionPreference = 'SilentlyContinue'
$HermesExe = {hermes}
$WeChatExe = {wechat}
$WeChatInstances = {count}
$ClickLogin = {click}
function Start-MissingApp([string]$Exe, [int]$Desired) {{
    if ([string]::IsNullOrWhiteSpace($Exe) -or -not (Test-Path -LiteralPath $Exe)) {{ return }}
    $running = @(Get-CimInstance Win32_Process | Where-Object {{ $_.ExecutablePath -eq $Exe }}).Count
    for ($i = $running; $i -lt $Desired; $i++) {{ Start-Process -FilePath $Exe }}
}}
Start-MissingApp $HermesExe 1
Start-MissingApp $WeChatExe $WeChatInstances
if ($ClickLogin -and -not [string]::IsNullOrWhiteSpace($WeChatExe)) {{
    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes
    $ids = @(Get-CimInstance Win32_Process | Where-Object {{ $_.ExecutablePath -eq $WeChatExe }} | ForEach-Object ProcessId)
    foreach ($id in $ids) {{
        $root = [System.Windows.Automation.AutomationElement]::RootElement
        $condition = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ProcessIdProperty, $id)
        $window = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $condition)
        if ($null -ne $window) {{
            foreach ($name in @('登录','Login')) {{
                $buttonCondition = New-Object System.Windows.Automation.AndCondition(
                    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $name)),
                    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)))
                $button = $window.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $buttonCondition)
                if ($null -ne $button) {{ $button.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); break }}
            }}
        }}
    }}
}}
'''


class ScheduledRestartRestoreModule:
    def __init__(self, context):
        self.context = context
        self.local_appdata = Path(context["local_appdata"])
        self.runtime_dir = self.local_appdata / "ROBINToolbox" / "modules" / "scheduled_restart_restore"
        self.config_store = context["config_store"]
        self.tasks = context["tasks"]
        self.runner = context["runner"]
        self.now = context.get("now", datetime.now)

    def get_config(self):
        defaults = dict(DEFAULT_CONFIG)
        defaults["hermes_exe"] = str(
            self.local_appdata / "hermes" / "hermes-agent" / "apps" /
            "desktop" / "release" / "win-unpacked" / "Hermes.exe"
        )
        program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        defaults["wechat_exe"] = str(program_files / "Tencent" / "WeChat" / "WeChat.exe")
        return self.config_store.load("scheduled_restart_restore", defaults)

    def set_config(self, config):
        merged = {**DEFAULT_CONFIG, **config}
        try:
            hour, minute = map(int, merged["restart_time"].split(":"))
        except (ValueError, AttributeError):
            raise ValueError("重启时间必须为 HH:MM")
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError("重启时间超出范围")
        if not 1 <= int(merged["interval_days"]) <= 365:
            raise ValueError("间隔天数必须在 1 到 365 之间")
        if not 0 <= int(merged["warning_minutes"]) <= 120:
            raise ValueError("提醒分钟必须在 0 到 120 之间")
        if not 0 <= int(merged["wechat_instances"]) <= 10:
            raise ValueError("微信实例数必须在 0 到 10 之间")
        self.config_store.save("scheduled_restart_restore", merged)
        return {"ok": True, "config": merged}

    def status(self):
        records = []
        for name in (RESTART_TASK, RESTORE_TASK):
            info = self.tasks.task_info(name)
            records.append({"name": name, "state": info.get("state", "不存在") if info else "不存在",
                            "next_run": info.get("next_run", "-") if info else "-",
                            "action": info.get("action", "") if info else "",
                            "owner": info.get("owner", "") if info else ""})
        existing = [record for record in records if record["state"] != "不存在"]
        runtime = str(self.runtime_dir).casefold()
        legacy_root = str(self.local_appdata / "HermesAutomation").casefold()

        def is_robin(record):
            return (record.get("owner") == "ROBIN" or
                    runtime in record.get("action", "").casefold())

        def is_legacy(record):
            action = record.get("action", "").casefold()
            if record["name"] == RESTART_TASK:
                return (legacy_root in action or
                        ("shutdown.exe" in action and "/g" in action and "/t" in action))
            return legacy_root in action

        if existing and all(is_robin(record) for record in existing):
            state, label = ("enabled", "已启用") if len(existing) == 2 else ("partial", "部分启用")
        elif existing and all(is_legacy(record) for record in existing):
            state, label = "legacy", "检测到旧版"
        elif existing:
            state, label = "external", "检测到同名任务"
        else:
            state, label = "disabled", "未启用"
        return {"state": state, "label": label, "tasks": records,
                "detail": "兼容检测 HermesAutomation；不会自动迁移或覆盖。"}

    def enable(self, *, migrate_legacy: bool = False):
        current = self.status()
        if current["state"] == "external":
            raise PermissionError("检测到同名但不属于 ROBIN/旧版 HermesAutomation 的任务，已拒绝覆盖")
        if current["state"] == "legacy" and not migrate_legacy:
            raise PermissionError("检测到旧版计划任务；必须在界面中明确确认迁移后才能替换")
        config = self.get_config()
        boundary, _ = calculate_trigger(self.now(), config["restart_time"], config["warning_minutes"])
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        script_path = self.runtime_dir / "RestoreAppsAfterLogon.ps1"
        script_path.write_text(build_restore_script(config), encoding="utf-8-sig")
        restart_path = self.runtime_dir / "RestartTask.xml"
        restore_path = self.runtime_dir / "RestoreTask.xml"
        restart_path.write_text(build_restart_task_xml(boundary, int(config["interval_days"]), int(config["warning_minutes"]) * 60), encoding="utf-16")
        restore_path.write_text(build_restore_task_xml(script_path), encoding="utf-16")
        created_now = []
        for name, path in ((RESTART_TASK, restart_path), (RESTORE_TASK, restore_path)):
            result = self.tasks.create_xml(name, path)
            if result is not None and getattr(result, "returncode", 0) != 0:
                if current["state"] == "disabled":
                    for created_name in reversed(created_now):
                        self.tasks.delete(created_name)
                message = getattr(result, "stderr", "") or getattr(result, "stdout", "") or "未知错误"
                raise RuntimeError(f"注册计划任务失败：{name}：{message}")
            created_now.append(name)
        return {"ok": True, "message": "已部署脚本并注册两个计划任务", "status": self.status()}

    def disable(self):
        deleted, preserved = [], []
        for name in (RESTART_TASK, RESTORE_TASK):
            info = self.tasks.task_info(name)
            if not info:
                continue
            if (info.get("owner") == "ROBIN" or
                    str(self.runtime_dir).casefold() in info.get("action", "").casefold()):
                self.tasks.delete(name); deleted.append(name)
            else:
                preserved.append(name)
        return {"ok": True, "message": f"已删除 {len(deleted)} 个自有任务；保留 {len(preserved)} 个非自有/旧版任务", "status": self.status()}

    def preview(self):
        config = self.get_config()
        result = self.runner.run(["shutdown.exe", "/g", "/t", str(int(config["warning_minutes"]) * 60)], dry_run=True)
        return {"ok": True, "dry_run": result.dry_run, "command": result.stdout,
                "message": "仅预览：不会重启、关闭或登录任何应用。"}

    def cancel_pending_restart(self, *, confirmed=False):
        if not confirmed:
            raise PermissionError("取消待重启前必须明确确认")
        result = self.runner.run(["shutdown.exe", "/a"])
        return {"ok": result.returncode == 0, "message": result.stdout or result.stderr}

    def details(self):
        return {"summary": "重启任务与登录后恢复任务相互独立。", "tasks": [RESTART_TASK, RESTORE_TASK],
                "safety": "不请求或保存 PIN/密码；测试按钮始终 dry-run；Windows 登录前不会恢复应用。"}
