#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SessionStart 钩子的 WorkBuddy 版包装。

原生脚本只要在 CWD 找不到书项目就会把报错打到会话里，这会让所有无关会话也被污染。
这里先判断当前目录（含祖先）是否存在 `.webnovel/state.json`，不在网文项目内就直接静默退出。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

MAX_DEPTH = 6


def find_project(start: Path) -> Path | None:
    current = start.resolve()
    for _ in range(MAX_DEPTH):
        if (current / ".webnovel" / "state.json").is_file():
            return current
        if current.parent == current:
            break
        current = current.parent
    return None


def main() -> int:
    workspace = Path(os.environ.get("CODEBUDDY_PROJECT_DIR") or os.getcwd())
    project = find_project(workspace)
    if project is None:
        return 0

    runtime = Path(os.environ.get("NOVEL_ROOT") or Path(__file__).resolve().parents[1])
    script = runtime / "hooks" / "session_start.py"
    if not script.is_file():
        return 0

    env = dict(os.environ)
    env["NOVEL_ROOT"] = str(runtime)
    env["CODEBUDDY_PROJECT_DIR"] = str(project)

    if str(os.environ.get("NOVEL_HOOK_TRACE") or "").strip().lower() in {"1", "true", "yes", "on"}:
        try:
            from datetime import datetime

            log = runtime / "logs" / "hooks.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("a", encoding="utf-8") as fh:
                fh.write(f"{datetime.now().isoformat(timespec='seconds')}\tsession_start\tfire\t{project}\n")
        except Exception:
            pass
    try:
        subprocess.run(
            [sys.executable, "-X", "utf8", str(script)],
            env=env,
            timeout=5,
            check=False,
        )
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
