from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET
import pytest

from robin_toolbox.core import ConfigStore
from robin_toolbox.runner import CommandResult, CommandRunner
from robin_toolbox.modules.scheduled_restart_restore.module import (
    ScheduledRestartRestoreModule, RESTART_TASK, RESTORE_TASK,
    calculate_trigger, build_restart_task_xml, build_restore_task_xml,
)


class FakeTasks:
    def __init__(self, info=None, create_result=None):
        self.info = dict(info or {})
        self.created = []
        self.deleted = []
        self.create_result = create_result

    def task_info(self, name): return self.info.get(name)
    def create_xml(self, name, xml_path):
        raw = Path(xml_path).read_bytes()
        self.created.append((name, Path(xml_path), raw))
        self.info[name] = {"state": "Ready", "next_run": "2026-08-02 01:55", "action": str(xml_path)}
        return self.create_result
    def delete(self, name): self.deleted.append(name); self.info.pop(name, None)


def make_module(tmp_path, tasks=None, executor=None):
    return ScheduledRestartRestoreModule({
        "local_appdata": tmp_path,
        "config_store": ConfigStore(tmp_path / "ROBINToolbox"),
        "tasks": tasks or FakeTasks(),
        "runner": CommandRunner(executor or (lambda args: CommandResult(0, "ok", ""))),
        "now": lambda: datetime(2026, 7, 30, 12, 0),
    })


def test_trigger_time_subtracts_warning_across_midnight():
    boundary, trigger_time = calculate_trigger(datetime(2026, 7, 30, 12), "00:03", 5)
    assert boundary == datetime(2026, 7, 30, 23, 58)
    assert trigger_time == "23:58"
    boundary2, trigger_time2 = calculate_trigger(datetime(2026, 7, 30, 12), "02:00", 5)
    assert boundary2 == datetime(2026, 7, 31, 1, 55)
    assert trigger_time2 == "01:55"


def test_restart_xml_contains_interval_warning_and_safe_missed_run_policy():
    xml = build_restart_task_xml(datetime(2026, 7, 31, 1, 55), 3, 300)
    assert "<DaysInterval>3</DaysInterval>" in xml
    assert "shutdown.exe" in xml and "/g /t 300" in xml
    assert "<StartWhenAvailable>false</StartWhenAvailable>" in xml
    assert "<WakeToRun>true</WakeToRun>" in xml


def test_restore_xml_escapes_user_and_script_path_special_characters():
    xml = build_restore_task_xml(Path(r"C:\Users\A&B\恢复.ps1"), user_id=r"DOMAIN\A&B")
    ET.fromstring(xml)
    assert "A&amp;B" in xml


def test_enable_deploys_utf16_xml_scripts_and_registers_two_tasks(tmp_path):
    tasks = FakeTasks(); module = make_module(tmp_path, tasks)
    result = module.enable()
    assert result["ok"]
    assert [x[0] for x in tasks.created] == [RESTART_TASK, RESTORE_TASK]
    assert all(raw.startswith((b"\xff\xfe", b"\xfe\xff")) for _, _, raw in tasks.created)
    assert (module.runtime_dir / "RestoreAppsAfterLogon.ps1").exists()
    restart_xml = (module.runtime_dir / "RestartTask.xml").read_text(encoding="utf-16")
    restore_xml = (module.runtime_dir / "RestoreTask.xml").read_text(encoding="utf-16")
    assert "2026-07-31T01:55:00" in restart_xml
    assert "PT45S" in restore_xml
    assert "<UserId>" in restore_xml and "<LogonType>InteractiveToken</LogonType>" in restore_xml


def test_config_defaults_save_and_script_has_no_credentials(tmp_path):
    module = make_module(tmp_path)
    config = module.get_config()
    assert config["interval_days"] == 3 and config["restart_time"] == "02:00"
    assert config["warning_minutes"] == 5 and config["wechat_instances"] == 2
    assert config["hermes_exe"].endswith("Hermes.exe")
    assert config["wechat_exe"].endswith("WeChat.exe")
    module.set_config({**config, "hermes_exe": "C:/程序/Hermes.exe", "wechat_exe": "C:/微信/WeChat.exe"})
    module.enable()
    script = (module.runtime_dir / "RestoreAppsAfterLogon.ps1").read_text(encoding="utf-8")
    assert "C:/程序/Hermes.exe" in script and "C:/微信/WeChat.exe" in script
    assert "password" not in script.casefold() and "pin" not in script.casefold()
    assert "登录" in script


def test_status_recognizes_legacy_and_reports_both_tasks(tmp_path):
    legacy = str(tmp_path / "HermesAutomation" / "RestoreAppsAfterLogon.ps1")
    tasks = FakeTasks({
        RESTART_TASK: {"state": "Ready", "next_run": "2026-08-02 01:55", "action": legacy},
        RESTORE_TASK: {"state": "Ready", "next_run": "At logon", "action": legacy},
    })
    status = make_module(tmp_path, tasks).status()
    assert status["state"] == "legacy"
    assert len(status["tasks"]) == 2
    assert status["tasks"][0]["next_run"] == "2026-08-02 01:55"


def test_disable_preserves_legacy_tasks_and_deletes_only_owned_tasks(tmp_path):
    runtime = tmp_path / "ROBINToolbox" / "modules" / "scheduled_restart_restore"
    tasks = FakeTasks({
        RESTART_TASK: {"state": "Ready", "next_run": "x", "action": str(runtime / "RestartTask.xml")},
        RESTORE_TASK: {"state": "Ready", "next_run": "x", "action": str(tmp_path / "HermesAutomation" / "legacy.ps1")},
    })
    result = make_module(tmp_path, tasks).disable()
    assert tasks.deleted == [RESTART_TASK]
    assert "保留" in result["message"]


def test_disable_removes_both_tasks_when_robin_owner_marker_is_present(tmp_path):
    tasks = FakeTasks({
        RESTART_TASK: {"state": "Ready", "next_run": "x", "action": "shutdown.exe /g /t 300", "owner": "ROBIN"},
        RESTORE_TASK: {"state": "Ready", "next_run": "x", "action": "powershell.exe restore.ps1", "owner": "ROBIN"},
    })
    result = make_module(tmp_path, tasks).disable()
    assert tasks.deleted == [RESTART_TASK, RESTORE_TASK]
    assert "已删除 2" in result["message"]


def test_enable_refuses_to_overwrite_external_same_named_tasks(tmp_path):
    tasks = FakeTasks({
        RESTART_TASK: {"state": "Ready", "next_run": "x", "action": "other.exe", "owner": ""},
        RESTORE_TASK: {"state": "Ready", "next_run": "x", "action": "other.exe", "owner": ""},
    })
    with pytest.raises(PermissionError):
        make_module(tmp_path, tasks).enable()
    assert tasks.created == []


def test_legacy_tasks_require_explicit_migration_flag(tmp_path):
    legacy = str(tmp_path / "HermesAutomation" / "RestoreAppsAfterLogon.ps1")
    tasks = FakeTasks({
        RESTART_TASK: {"state": "Ready", "next_run": "x", "action": "shutdown.exe /g /t 300", "owner": ""},
        RESTORE_TASK: {"state": "Ready", "next_run": "x", "action": legacy, "owner": ""},
    })
    module = make_module(tmp_path, tasks)
    with pytest.raises(PermissionError, match="迁移"):
        module.enable()
    assert tasks.created == []
    assert module.enable(migrate_legacy=True)["ok"]


def test_mixed_robin_and_external_tasks_are_not_treated_as_owned(tmp_path):
    module = make_module(tmp_path)
    module.tasks.info = {
        RESTART_TASK: {"state": "Ready", "action": str(module.runtime_dir / "RestartTask.xml"), "owner": "ROBIN"},
        RESTORE_TASK: {"state": "Ready", "action": "C:/ThirdParty/restore.ps1", "owner": ""},
    }
    assert module.status()["state"] == "external"
    with pytest.raises(PermissionError):
        module.enable()


def test_mixed_legacy_and_external_tasks_are_not_treated_as_legacy(tmp_path):
    module = make_module(tmp_path)
    module.tasks.info = {
        RESTART_TASK: {"state": "Ready", "action": "C:/ThirdParty/restart.exe", "owner": ""},
        RESTORE_TASK: {"state": "Ready", "action": str(tmp_path / "HermesAutomation" / "RestoreAppsAfterLogon.ps1"), "owner": ""},
    }
    assert module.status()["state"] == "external"


def test_enable_reports_schtasks_registration_failure(tmp_path):
    tasks = FakeTasks(create_result=CommandResult(1, "", "denied"))
    with pytest.raises(RuntimeError, match="denied"):
        make_module(tmp_path, tasks).enable()


def test_second_registration_failure_rolls_back_new_first_task(tmp_path):
    class FailingSecond(FakeTasks):
        def create_xml(self, name, xml_path):
            super().create_xml(name, xml_path)
            return CommandResult(0, "ok", "") if len(self.created) == 1 else CommandResult(1, "", "second failed")

    tasks = FailingSecond()
    with pytest.raises(RuntimeError, match="second failed"):
        make_module(tmp_path, tasks).enable()
    assert tasks.deleted == [RESTART_TASK]


def test_preview_is_dry_run_and_cancel_requires_confirmation(tmp_path):
    seen = []
    module = make_module(tmp_path, executor=lambda args: seen.append(args) or CommandResult(0, "ok", ""))
    preview = module.preview()
    assert preview["dry_run"] and seen == []
    with pytest.raises(PermissionError): module.cancel_pending_restart(confirmed=False)
    module.cancel_pending_restart(confirmed=True)
    assert seen == [["shutdown.exe", "/a"]]


def test_invalid_config_is_rejected(tmp_path):
    module = make_module(tmp_path)
    with pytest.raises(ValueError): module.set_config({**module.get_config(), "restart_time": "25:99"})
    with pytest.raises(ValueError): module.set_config({**module.get_config(), "interval_days": 0})
