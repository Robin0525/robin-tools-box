from __future__ import annotations

import subprocess
from dataclasses import dataclass
from typing import Callable, Sequence


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""
    dry_run: bool = False


class CommandRunner:
    """可注入执行器；测试和预览不会产生系统副作用。"""

    def __init__(self, executor: Callable[[list[str]], CommandResult] | None = None):
        self._executor = executor or self._subprocess_executor

    @staticmethod
    def _subprocess_executor(args: list[str]) -> CommandResult:
        cp = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        return CommandResult(cp.returncode, cp.stdout, cp.stderr)

    def run(self, args: Sequence[str], *, dry_run: bool = False) -> CommandResult:
        command = [str(x) for x in args]
        if dry_run:
            return CommandResult(0, "DRY-RUN: " + subprocess.list2cmdline(command), "", True)
        return self._executor(command)
