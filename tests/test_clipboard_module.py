import json
import time
from pathlib import Path
import pytest

from robin_toolbox.core import ConfigStore
from robin_toolbox.modules.clipboard_link_opener.module import ClipboardLinkOpenerModule


class FakeProcess:
    pid = 4321

    def poll(self):
        return None


@pytest.fixture(autouse=True)
def startup_calls(monkeypatch):
    calls = []
    monkeypatch.setattr('robin_toolbox.modules.clipboard_link_opener.module.set_login_startup', calls.append)
    return calls


def test_enable_waits_for_real_worker_before_registering_login_startup(tmp_path, startup_calls, monkeypatch):
    seen = []
    def start(args, **kwargs):
        state = Path(args[-1])
        assert not state.exists()
        assert startup_calls == []
        state.write_text(json.dumps({'pid': 4321, 'heartbeat': time.time()}), encoding='utf-8')
        seen.append((args, kwargs))
        return FakeProcess()

    monkeypatch.setattr('sys.frozen', True, raising=False)
    module = ClipboardLinkOpenerModule({
        "config_store": ConfigStore(tmp_path),
        "process_factory": start,
        "watcher_command": lambda: ["ROBIN工具箱.exe", "--clipboard-link-watcher"],
    })

    result = module.enable()

    assert result["ok"] is True
    assert "watcher_pid" not in ConfigStore(tmp_path).load("clipboard_link_opener")
    assert seen[0][0][:2] == ["ROBIN工具箱.exe", "--clipboard-link-watcher"]
    assert seen[0][0][2] == "--clipboard-link-state"
    assert startup_calls == [seen[0][0]]
    assert seen[0][1]['env']['PYINSTALLER_RESET_ENVIRONMENT'] == '1'


def test_failed_worker_is_not_reported_as_enabled_or_registered(tmp_path, startup_calls):
    process = FakeProcess()
    process.poll = lambda: 1
    module = ClipboardLinkOpenerModule({
        'config_store': ConfigStore(tmp_path), 'process_factory': lambda *a, **kw: process,
        'watcher_command': lambda: ['toolbox.exe', '--clipboard-link-watcher'],
    })
    result = module.enable()
    assert result['ok'] is False
    assert result['status']['state'] == 'disabled'
    assert startup_calls == []
    assert not module._state_path().exists()


def test_startup_timeout_does_not_fake_a_heartbeat(tmp_path, startup_calls, monkeypatch):
    ticks = iter([0, 21])
    monkeypatch.setattr('robin_toolbox.modules.clipboard_link_opener.module.time.monotonic', lambda: next(ticks))
    module = ClipboardLinkOpenerModule({
        'config_store': ConfigStore(tmp_path), 'process_factory': lambda *a, **kw: FakeProcess(),
        'watcher_command': lambda: ['toolbox.exe', '--clipboard-link-watcher'],
    })
    assert module.enable()['ok'] is False
    assert startup_calls == []


def test_disable_removes_login_startup_even_without_live_worker(tmp_path, startup_calls):
    module = ClipboardLinkOpenerModule({'config_store': ConfigStore(tmp_path)})
    assert module.disable()['ok'] is True
    assert startup_calls == [None]


def test_enable_existing_worker_repairs_startup_without_spawning(tmp_path, startup_calls):
    module = ClipboardLinkOpenerModule({
        'config_store': ConfigStore(tmp_path),
        'process_factory': lambda *a, **kw: pytest.fail('duplicate worker'),
        'watcher_command': lambda: ['toolbox.exe', '--clipboard-link-watcher'],
    })
    state = module._state_path()
    state.parent.mkdir()
    state.write_text(json.dumps({'pid': 4321, 'heartbeat': time.time()}), encoding='utf-8')
    assert module.enable()['ok'] is True
    assert startup_calls == [module._watcher_command()]


def test_launcher_placeholder_is_not_a_running_worker(tmp_path):
    module = ClipboardLinkOpenerModule({'config_store': ConfigStore(tmp_path)})
    state = module._state_path()
    state.parent.mkdir()
    state.write_text(json.dumps({'heartbeat': time.time()}), encoding='utf-8')
    assert module.status()['state'] == 'disabled'


def test_status_treats_a_stale_watcher_pid_as_disabled(tmp_path, monkeypatch):
    store = ConfigStore(tmp_path)
    store.save("clipboard_link_opener", {"watcher_pid": 27356})
    module = ClipboardLinkOpenerModule({"config_store": store})
    monkeypatch.setattr("robin_toolbox.modules.clipboard_link_opener.module.os.kill", lambda pid, signal: (_ for _ in ()).throw(SystemError("kill failed")))

    assert module.status()["state"] == "disabled"


def test_status_uses_a_recent_watcher_heartbeat_instead_of_launcher_pid(tmp_path):
    state = tmp_path / "runtime" / "clipboard_link_opener.json"
    state.parent.mkdir()
    state.write_text(json.dumps({"pid": 24064, "heartbeat": time.time()}), encoding="utf-8")
    module = ClipboardLinkOpenerModule({"config_store": ConfigStore(tmp_path), "watcher_state_path": state})

    assert module.status() == {"state": "enabled", "label": "监听中", "detail": "后台进程 PID 24064"}


def test_default_dock_timeout_is_exposed_in_module_config(tmp_path):
    module = ClipboardLinkOpenerModule({"config_store": ConfigStore(tmp_path)})

    assert module.get_config()["popup_timeout_seconds"] == 15

    result = module.set_config({"poll_interval_ms": 400, "popup_timeout_seconds": 8})

    assert result['config']['poll_interval_ms'] == 400
    assert result['config']['popup_timeout_seconds'] == 8
    assert result['config']['auto_open'] is False
