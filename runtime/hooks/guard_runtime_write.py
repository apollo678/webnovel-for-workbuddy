#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any


DISABLE_ENV = "WEBNOVEL_DISABLE_RUNTIME_GUARD_HOOK"
# state.json is intentionally NOT protected: audits routinely require bulk
# fixes that update_state.py flags cannot express, and state.json has its own
# backup + rebuild path (issue #113).
PROTECTED_SUFFIXES = (
    ".story-system/commits/",
    ".webnovel/index.db",
    ".webnovel/vectors.db",
    ".webnovel/memory_scratchpad.json",
    ".webnovel/projection_log.jsonl",
)
ALLOWED_RUNTIME_MARKERS = (
    "webnovel.py",
    "chapter-commit",
    "write-gate",
    "projections retry",
    "projections replay",
)


def _truthy(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _load_input() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _normalized_path(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    raw = raw.replace("\\", "/")
    try:
        if ":" in raw[:3]:
            raw = PureWindowsPath(str(value)).as_posix()
        else:
            raw = PurePosixPath(raw).as_posix()
    except Exception:
        pass
    return raw.lower()


def _trace(event: str, detail: str = "") -> None:
    """NOVEL_HOOK_TRACE=1 时留痕，用于确认钩子在真实会话里到底有没有被触发。"""
    if not _truthy(os.environ.get("NOVEL_HOOK_TRACE")):
        return
    try:
        from datetime import datetime
        from pathlib import Path

        root = Path(os.environ.get("NOVEL_ROOT") or Path(__file__).resolve().parents[1])
        log = root / "logs" / "hooks.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now().isoformat(timespec='seconds')}\tguard\t{event}\t{detail}\n")
    except Exception:
        pass


def _deny(message: str) -> int:
    """WorkBuddy 的 PreToolUse 阻断协议：stdout 出 JSON + 退出码 2。

    permissionDecisionReason 会回传给 Agent，stopReason 保证退出码 2 这条路径也有话可说
    （宿主在退出码 2 时优先读 stdout 的 stopReason/reason，stderr 只是兜底）。
    """
    payload = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": message,
        },
        "systemMessage": message,
        "stopReason": message,
    }
    _trace("deny", message[:120])
    print(json.dumps(payload, ensure_ascii=False))
    return 2


def _tool_input(payload: dict[str, Any]) -> dict[str, Any]:
    value = payload.get("tool_input") or payload.get("toolInput") or payload.get("input") or {}
    return value if isinstance(value, dict) else {}


def _tool_name(payload: dict[str, Any]) -> str:
    return str(payload.get("tool_name") or payload.get("toolName") or payload.get("tool") or "").strip()


def _file_path_from_tool_input(tool_input: dict[str, Any]) -> str:
    for key in ("file_path", "path", "filename"):
        value = tool_input.get(key)
        if value:
            return str(value)
    return ""


def _is_protected_path(path: str) -> bool:
    normalized = _normalized_path(path)
    if not normalized:
        return False
    return any(suffix in normalized for suffix in PROTECTED_SUFFIXES)


def _command_is_runtime_safe(command: str) -> bool:
    lowered = command.lower()
    return all(marker in lowered for marker in ("webnovel.py",)) and any(
        marker in lowered for marker in ("chapter-commit", "projections retry", "projections replay")
    )


# 写命令特征。注意不能写 \b>\b：`>` 不是单词字符，两侧都不存在 \b 边界，
# 那样写会导致 `echo x > .webnovel/index.db` 这类最常见的绕过写法漏检。
# 但也不能把裸 `>` 直接当写标记：`2>&1`、`2>/dev/null` 只是重定向 stderr，
# `cat .webnovel/projection_log.jsonl 2>&1` 是正常排查读法，误杀会挡住调试。
_WRITE_CMD_RE = re.compile(
    r"(?:out-file|set-content|add-content|copy-item|move-item|"
    r"\bpython3?\b|\bsqlite3?\b|\bcp\b|\bmv\b|\bdd\b|\btee\b|\brm\b|\bdel\b)",
    re.IGNORECASE,
)
# 只有“重定向目标本身落在受保护路径上”才算写入：`> .webnovel/index.db`、`>> $PWD/.story-system/commits/x.json`。
_REDIRECT_TO_PROTECTED_RE = re.compile(
    r">>?\s*[\"']?[^\s|;&<>\"']*(?:" + "|".join(re.escape(s) for s in PROTECTED_SUFFIXES) + ")",
    re.IGNORECASE,
)


def _looks_like_direct_projection_write(command: str) -> bool:
    lowered = command.lower().replace("\\", "/")
    if _command_is_runtime_safe(lowered):
        return False
    protected_hit = any(suffix in lowered for suffix in PROTECTED_SUFFIXES)
    if protected_hit and (
        _WRITE_CMD_RE.search(lowered) or _REDIRECT_TO_PROTECTED_RE.search(lowered)
    ):
        return True
    if "chapter_commit.py" in lowered and "webnovel.py" not in lowered:
        return True
    return False


def main() -> int:
    if _truthy(os.environ.get(DISABLE_ENV)):
        return 0

    payload = _load_input()
    tool_input = _tool_input(payload)
    tool = _tool_name(payload)

    command = str(tool_input.get("command") or "")
    if tool.lower() == "bash" or command:
        if _looks_like_direct_projection_write(command):
            return _deny(
                "webnovel 已拦截对 Story System / read-model 文件的直接写入或绕过命令。请改用 webnovel.py 的 write-gate、chapter-commit 或 projections retry/replay。"
            )
        _trace("allow", f"bash:{command[:60]}")
        return 0

    path = _file_path_from_tool_input(tool_input)
    if _is_protected_path(path):
        return _deny(
            "webnovel 已拦截对 Story System / read-model 文件的直接编辑。请通过运行时命令提交，以保证 commit / projection 的一致性。"
        )
    _trace("allow", f"{tool}:{path[:80]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
