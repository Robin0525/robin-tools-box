from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from robin_toolbox.browsers import defaults, validate
from robin_toolbox.clipboard_startup import set_login_startup


class ClipboardLinkOpenerModule:
    """Starts a per-user clipboard watcher; it never reads clipboard on import."""

    module_id = "clipboard_link_opener"

    def __init__(self, context):
        self.context = context
        self.config_store = context["config_store"]
        self.process_factory = context.get("process_factory", subprocess.Popen)

    def _config(self):
        saved = self.config_store.load(self.module_id)
        return {**defaults(), **saved} if 'browsers' not in saved else saved

    def _state_path(self):
        return Path(self.context.get(
            "watcher_state_path",
            Path(self.config_store.root) / "runtime" / f"{self.module_id}.json",
        ))

    def _watcher_state(self):
        try:
            state = json.loads(self._state_path().read_text(encoding="utf-8"))
            heartbeat = float(state["heartbeat"])
            if not isinstance(state.get("pid"), int) or state["pid"] <= 0:
                return None
        except (KeyError, OSError, TypeError, ValueError):
            return None
        interval_seconds = int(self._config().get("poll_interval_ms", 500)) / 1000
        if time.time() - heartbeat > max(3, interval_seconds * 3):
            return None
        return state

    def status(self):
        state = self._watcher_state()
        if state:
            pid = state.get("pid")
            detail = f"后台进程 PID {pid}" if pid else "后台监听进程正在启动"
            return {"state": "enabled", "label": "监听中", "detail": detail}
        return {"state": "disabled", "label": "未启用", "detail": "不会读取剪贴板"}

    def _watcher_command(self):
        injected = self.context.get("watcher_command")
        if injected:
            command = injected()
        elif getattr(sys, "frozen", False):
            command = [sys.executable, "--clipboard-link-watcher"]
        else:
            python = Path(sys.executable)
            windowless = python.with_name("pythonw.exe")
            command = [str(windowless if windowless.exists() else python),
                       str(Path(__file__).resolve().parents[4] / "run.py"), "--clipboard-link-watcher"]
        return command + ["--clipboard-link-state", str(self._state_path())]

    def enable(self):
        if self.status()["state"] == "enabled":
            set_login_startup(self._watcher_command())
            return {"ok": True, "message": "剪贴板链接打开器已在监听", "status": self.status()}
        state_path = self._state_path()
        state_path.parent.mkdir(parents=True, exist_ok=True)
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
        log_path = state_path.with_suffix(".log")
        # A onefile listener must own its unpacked files after the toolbox exits.
        env = dict(os.environ)
        if getattr(sys, "frozen", False):
            env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        with log_path.open("ab") as log:
            process = self.process_factory(
                self._watcher_command(), creationflags=flags, close_fds=True,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log, env=env,
            )
        deadline = time.monotonic() + 20
        while not self._watcher_state():
            if process.poll() is not None or time.monotonic() >= deadline:
                return {"ok": False, "message": f"监听启动失败或超时，请查看日志：{log_path}", "status": self.status()}
            time.sleep(0.1)
        set_login_startup(self._watcher_command())
        config = self._config()
        config.pop("watcher_pid", None)
        self.config_store.save(self.module_id, config)
        return {"ok": True, "message": "已开始监听，并已开启 Windows 登录自启", "status": self.status()}

    def disable(self):
        set_login_startup(None)
        state = self._watcher_state() or {}
        pid = state.get("pid")
        if pid:
            subprocess.run(["taskkill.exe", "/PID", str(pid), "/T", "/F"], capture_output=True, check=False)
        self._state_path().unlink(missing_ok=True)
        config = self._config()
        config.pop("watcher_pid", None)
        self.config_store.save(self.module_id, config)
        return {"ok": True, "message": "已停止剪贴板链接监听", "status": self.status()}

    def get_config(self):
        return self._config()

    def set_config(self, config):
        current = validate({**self._config(), **config})
        self.config_store.save(self.module_id, current)
        return {"ok": True, "config": current}

    def details(self):
        return {
            "summary": "仅在启用后读取当前用户剪贴板的纯文本；发现 HTTP/HTTPS 链接才在屏幕顶端显示操作坞。",
            "browsers": "支持自动发现 Cent、Edge、Chrome 等浏览器，也可自行添加 EXE、筛选图标和设置独立默认浏览器。",
            "auto_open": "配置中单独开启自动打开后，复制链接将直接用指定浏览器打开；默认关闭。",
            "privacy": "不上传、不记录剪贴板内容；点取消不会打开链接。",
            "startup": "启用后在 Windows 登录时自动监听；停用同时移除本工具的登录自启项。",
        }
