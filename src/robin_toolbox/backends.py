from __future__ import annotations

import json
from pathlib import Path

from .runner import CommandRunner


class WindowsRegistryBackend:
    def __init__(self, api=None):
        if api is None:
            import winreg as api
        self.api = api

    def get_default(self, key: str):
        try:
            with self.api.OpenKey(self.api.HKEY_CURRENT_USER, key, 0, self.api.KEY_READ) as handle:
                return self.api.QueryValueEx(handle, "")[0]
        except (FileNotFoundError, OSError):
            return None

    def set_default(self, key: str, value: str):
        with self.api.CreateKeyEx(self.api.HKEY_CURRENT_USER, key, 0, self.api.KEY_WRITE) as handle:
            self.api.SetValueEx(handle, "", 0, self.api.REG_SZ, value)

    def delete_tree(self, key: str):
        try:
            with self.api.OpenKey(self.api.HKEY_CURRENT_USER, key, 0, self.api.KEY_READ | self.api.KEY_WRITE) as handle:
                children = []
                index = 0
                while True:
                    try:
                        children.append(self.api.EnumKey(handle, index)); index += 1
                    except OSError:
                        break
            for child in children:
                self.delete_tree(key + "\\" + child)
            self.api.DeleteKey(self.api.HKEY_CURRENT_USER, key)
        except (FileNotFoundError, OSError):
            return


class ScheduledTasksBackend:
    def __init__(self, runner: CommandRunner):
        self.runner = runner

    def task_info(self, name: str):
        parts = [part for part in name.split("\\") if part]
        if not parts:
            return None
        task_name = parts[-1].replace("'", "''")
        task_path = ("\\" + "\\".join(parts[:-1]) + "\\" if len(parts) > 1 else "\\").replace("'", "''")
        script = (
            "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false);"
            f"$t=Get-ScheduledTask -TaskPath '{task_path}' -TaskName '{task_name}' -ErrorAction Stop;"
            "$i=$t|Get-ScheduledTaskInfo; $a=$t.Actions|Select-Object -First 1;"
            "$next=if($i.NextRunTime){$i.NextRunTime.ToString('s')}else{'-'};"
            "[pscustomobject]@{State=[string]$t.State;NextRunTime=$next;"
            "Execute=$a.Execute;Arguments=$a.Arguments;Description=$t.Description}|ConvertTo-Json -Compress"
        )
        result = self.runner.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script])
        if result.returncode != 0:
            return None
        try:
            data = json.loads(result.stdout.strip())
        except (ValueError, TypeError):
            return None
        action = " ".join(x for x in (data.get("Execute", ""), data.get("Arguments", "")) if x).strip()
        description = data.get("Description", "") or ""
        return {"state": data.get("State", "Unknown"), "next_run": data.get("NextRunTime", "-"),
                "action": action, "owner": "ROBIN" if "ROBIN 工具箱" in description else ""}

    def create_xml(self, name: str, xml_path: Path | str):
        return self.runner.run(["schtasks.exe", "/Create", "/TN", name, "/XML", str(xml_path), "/F"])

    def delete(self, name: str):
        return self.runner.run(["schtasks.exe", "/Delete", "/TN", name, "/F"])
