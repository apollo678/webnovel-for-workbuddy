#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Python 解释器自愈。

为什么需要：技能里的命令块首行会 source env.sh，把 `python` 指向装了依赖的环境。
但真实会话中，模型并不总是照抄命令块——它可能直接用裸 `python` 拼一条新命令。
那样就会跑在没装 pydantic/filelock/aiohttp 的解释器上，
表现为"依赖缺失"或各种 ImportError，而且很难看出根因。

这里在入口处做一次检查：缺依赖就按安装时记录的路径重新执行自己。
对调用方完全透明，脚本参数原样传递。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

MARKER_NAME = ".python_path"


def _same(a: str, b: str) -> bool:
    try:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
    except OSError:
        return False


def ensure_host_python() -> None:
    try:
        import pydantic  # noqa: F401
        return
    except Exception:
        pass

    # 测试进程不能自我重启
    if "pytest" in sys.modules:
        return

    marker = Path(__file__).resolve().parent.parent / MARKER_NAME
    if not marker.is_file():
        return
    exe = marker.read_text(encoding="utf-8").strip()
    if not exe or not Path(exe).is_file() or _same(exe, sys.executable):
        return

    script = Path(sys.argv[0]).resolve()
    os.execv(exe, [exe, "-X", "utf8", str(script), *sys.argv[1:]])
