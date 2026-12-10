#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
webnovel for WorkBuddy · 安装后自检

分三层，越往下越接近"真的能不能用"：
  L1 环境层：解释器、依赖、env.sh、技能落位、无宿主残留写法
  L2 协议层：子代理寻址、hooks 结构、钩子阻断协议（模拟 payload 实跑）
  L3 主链层：真建一本书，跑完 合同→写前闸门→审查流水线→提交→投影→提交后闸门

除 L1 的 env.sh 项需要 Git Bash 外，其余全部用显式环境变量直调 Python，
干净机器上没有 bash 也能跑到 L3。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

def _normalize_path(raw: str) -> Path:
    """Windows 上把 /f/xxx 形态转成 F:/xxx。"""
    if os.name == "nt":
        matched = re.match(r"^/([A-Za-z])/(.*)$", raw)
        if matched:
            return Path(f"{matched.group(1).upper()}:/{matched.group(2)}")
    return Path(raw)


def _config_home() -> Path:
    """定位自检目标：默认查 install.py 默认装的那份，也就是当前工作区 .workbuddy/。

    宿主注入的 WORKBUDDY_CONFIG_DIR 恒为用户级 ~/.workbuddy、不随工作区变；
    若优先用它，项目级安装的自检会错查到用户级目录而误报 FAIL。因此默认只看
    CODEBUDDY_PROJECT_DIR；要验别处的安装，显式设 WEBNOVEL_VERIFY_HOME。
    """
    override = os.environ.get("WEBNOVEL_VERIFY_HOME")
    if override:
        return _normalize_path(override)
    ws = os.environ.get("CODEBUDDY_PROJECT_DIR")
    home = (_normalize_path(ws) if ws else Path.cwd()) / ".workbuddy"
    if (home / "webnovel-runtime" / "env.sh").is_file():
        return home
    # 兜底：工作区这份没装时，才允许用 WORKBUDDY_CONFIG_DIR 指向的旧安装做自检
    raw = os.environ.get("WORKBUDDY_CONFIG_DIR")
    if raw:
        candidate = _normalize_path(raw)
        if (candidate / "webnovel-runtime" / "env.sh").is_file():
            return candidate
    return home


WB_HOME = _config_home()
RUNTIME = WB_HOME / "webnovel-runtime"
SKILLS = WB_HOME / "skills"
ENV_SH = RUNTIME / "env.sh"
PRODUCT_SKILLS = (
    "webnovel-init",
    "webnovel-plan",
    "webnovel-write",
    "webnovel-review",
    "webnovel-query",
    "webnovel-learn",
    "webnovel-dashboard",
    "webnovel-doctor",
)

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"
results: list[tuple[str, str, str]] = []


class SkipCheck(RuntimeError):
    pass


class CheckFailed(AssertionError):
    pass


def check(name: str, fn) -> None:
    try:
        detail = fn() or ""
        results.append((PASS, name, str(detail)))
    except SkipCheck as exc:
        results.append((SKIP, name, str(exc)))
    except Exception as exc:  # noqa: BLE001
        results.append((FAIL, name, f"{type(exc).__name__}: {exc}"))


# --------------------------------------------------------------- 基础运行器
def py() -> Path:
    """解释器：优先 env.sh 里写死的那个。"""
    if ENV_SH.is_file():
        for line in ENV_SH.read_text(encoding="utf-8").splitlines():
            if line.startswith("export NOVEL_PY="):
                exe = line.split("=", 1)[1].strip().strip('"').strip("'")
                p = Path(exe.replace("$HOME", str(Path.home())))
                if p.is_file():
                    return p
    return Path(sys.executable)


def base_env() -> dict[str, str]:
    env = dict(os.environ)
    env["NOVEL_ROOT"] = RUNTIME.as_posix()
    env["NOVEL_SKILLS"] = SKILLS.as_posix()
    env["NOVEL_CLIENT_DIR"] = ".workbuddy"
    env.pop("NOVEL_PROJECT_ROOT", None)
    return env


def wn(*args: str, cwd: Path | None = None, timeout: int = 180) -> subprocess.CompletedProcess:
    """直接调 CLI，不经过 bash。"""
    cmd = [str(py()), "-X", "utf8", str(RUNTIME / "scripts" / "webnovel.py"), *args]
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=timeout, env=base_env())


def need(proc: subprocess.CompletedProcess, what: str) -> str:
    if proc.returncode != 0:
        raise CheckFailed(f"{what} 退出码 {proc.returncode}: {(proc.stderr or proc.stdout).strip()[-500:]}")
    return (proc.stdout or "").strip()


def need_json(proc: subprocess.CompletedProcess, what: str) -> dict:
    text = need(proc, what)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        if start >= 0:
            return json.loads(text[start:])
        raise CheckFailed(f"{what} 输出不是 JSON：{text[:200]}")


def bash() -> str | None:
    """
    找 bash。WorkBuddy 自带的 PortableGit 不一定在 PATH 里，
    只靠 which 会把"环境正常"误判成 SKIP。按优先级逐层回落。
    """
    candidates: list[str] = []
    env_bash = os.environ.get("CODEBUDDY_CODE_GIT_BASH_PATH")
    if env_bash:
        candidates.append(env_bash)
    found = shutil.which("bash")
    if found:
        candidates.append(found)
    for root in (WB_HOME, Path.home() / ".workbuddy"):
        candidates.extend(sorted((root / "binaries" / "PortableGit" / "versions").glob("*/bin/bash.exe"), reverse=True))
    for fixed in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe"):
        candidates.append(fixed)
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


# ------------------------------------------------------------------ L1 环境层
def c_env_sh() -> str:
    if not ENV_SH.is_file():
        raise FileNotFoundError(ENV_SH)
    if not bash():
        raise SkipCheck("本机无 Git Bash，跳过（技能内 bash 块依赖它，需确认 WorkBuddy 自带 Git Bash）")
    inner = "python -c 'import sys;print(sys.executable)'"
    cmd = '. "' + ENV_SH.as_posix() + '" && echo "$NOVEL_ROOT|$NOVEL_SKILLS|$NOVEL_PY|$(' + inner + ')"'
    proc = subprocess.run([bash(), "-c", cmd], capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise CheckFailed(f"sourcing 失败：{proc.stderr.strip()[-300:]}")
    parts = proc.stdout.strip().split("|")
    root, skills, exe, which = (parts + ["", "", "", ""])[:4]
    for label, value in (("NOVEL_ROOT", root), ("NOVEL_SKILLS", skills), ("NOVEL_PY", exe)):
        if not value:
            raise CheckFailed(f"{label} 为空")
    if not Path(exe).is_file():
        raise CheckFailed(f"NOVEL_PY 不存在：{exe}")
    if not which:
        raise CheckFailed("shim 后裸 python 不可用")
    if os.path.normcase(os.path.realpath(which)) != os.path.normcase(os.path.realpath(exe)):
        raise CheckFailed(f"裸 python 未命中依赖环境：{which}（应为 {exe}）")
    return f"{root} / 裸 python→{Path(which).name}"


FATAL_OUTPUT = (
    "parameter null or not set",
    "command not found",
    "ModuleNotFoundError",
    "env.sh: No such file",
    "No such file or directory",
)


SAFE_SUBCOMMANDS = {"where", "project-status", "doctor", "preflight", "placeholder-scan", "run-ledger"}
PLACEHOLDERS = {
    "{chapter_num}": "1", "{mode}": "default", "{title}": "测试", "{表名}": "场景写法",
    "{关键词}": "测试", "{题材}": "都市脑洞", "{volume_id}": "1", "{volume}": "1",
}


def _product_blocks():
    """遍历本产品 8 个技能，产出 (skill, index, block, 子命令集合)。"""
    for skill in PRODUCT_SKILLS:
        path = SKILLS / skill / "SKILL.md"
        if not path.is_file():
            continue
        for idx, block in enumerate(re.findall(r"```bash\n(.*?)```", path.read_text(encoding="utf-8"), re.S)):
            subs = set(re.findall(r"webnovel\.py[\"' ]+(?:--project-root\s+\S+\s+)?([a-z][\w-]*)", block))
            yield skill, idx, block, subs


def c_skill_blocks_syntax() -> str:
    """全部命令块先过 `bash -n`：语法层面不允许有任何一块是坏的。"""
    shell = bash()
    if not shell:
        raise SkipCheck("找不到 bash，无法做命令块语法检查")

    total = 0
    broken = []
    for skill, idx, block, _ in _product_blocks():
        total += 1
        proc = subprocess.run([shell, "-n", "-c", block], capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            broken.append(f"{skill}#{idx}: {proc.stderr.strip().splitlines()[-1][:100] if proc.stderr.strip() else '未知'}")
    if broken:
        raise CheckFailed(f"{len(broken)} 块语法错误：" + "；".join(broken[:4]))
    return f"{total} 个命令块语法全部通过"


def c_skill_blocks_run() -> str:
    """
    把可安全执行的命令块**原样**交给 bash 跑（不改写命令，只替换 {占位符}）。

    覆盖规则：块内所有 webnovel.py 子命令都属于只读集合，且不含未替换的占位符。
    写操作块（init/story-system/chapter-commit/update-state/backup 等）不在此列，
    它们由 L3 主链项按真实顺序验证，避免这里重复副作用。
    """
    shell = bash()
    if not shell:
        raise SkipCheck("找不到 bash，无法实跑命令块")

    tmp = Path(tempfile.mkdtemp(prefix="wn-blocks-"))
    try:
        book = tmp / "块测试书"
        need(wn("init", str(book), "块测试书", "都市脑洞", cwd=tmp), "init")

        ran: list[str] = []
        skipped_write = 0
        skipped_placeholder = 0
        for skill, idx, block, subs in _product_blocks():
            if not subs:
                continue
            if not subs <= SAFE_SUBCOMMANDS:
                skipped_write += 1
                continue
            body = block
            for key, value in PLACEHOLDERS.items():
                body = body.replace(key, value)
            if re.search(r"\{[a-z_\u4e00-\u9fff]+\}", body):
                skipped_placeholder += 1
                continue

            env = base_env()
            env["WORKBUDDY_CONFIG_DIR"] = str(WB_HOME)   # 让 shim 命中当前被测的安装位置
            env["CODEBUDDY_PROJECT_DIR"] = str(book)
            env["NOVEL_PROJECT_ROOT"] = str(book)
            env["CHAPTER_FILE"] = str(book / "正文" / "第0001章-测试.md")
            env["GENRE"] = "都市脑洞"
            env["CHAPTER_GOAL"] = "自检用目标"
            env["PROJECT_SLUG"] = book.name
            proc = subprocess.run(
                [shell, "-c", body], cwd=str(book), capture_output=True, text=True, timeout=300, env=env
            )
            out = (proc.stdout or "") + (proc.stderr or "")
            tag = f"{skill}#{idx}"
            if proc.returncode != 0:
                raise CheckFailed(f"{tag} 退出码 {proc.returncode}：{out.strip()[-400:]}")
            for pattern in FATAL_OUTPUT:
                if pattern in out:
                    raise CheckFailed(f"{tag} 报错「{pattern}」：{out.strip()[-300:]}")
            ran.append(tag)

        if len(ran) < 6:
            raise CheckFailed(f"只跑到 {len(ran)} 个只读块，覆盖不足（{ran}）")
        return (
            f"{len(ran)} 个只读块实跑通过（{len({t.split('#')[0] for t in ran})} 个技能）；"
            f"写操作块 {skipped_write} 个交由主链项验证；占位符块 {skipped_placeholder} 个跳过"
        )
    finally:
        _cleanup_residue(tmp)
        shutil.rmtree(tmp, ignore_errors=True)


def c_deps() -> str:
    proc = subprocess.run(
        [str(py()), "-c", "import pydantic,filelock,aiohttp;print(pydantic.VERSION)"],
        capture_output=True,
        text=True,
        timeout=60,
        env=base_env(),
    )
    version = need(proc, "依赖导入")

    # 自愈标记：模型直接用裸 python 时，入口脚本靠它重启到正确解释器
    marker = RUNTIME / ".python_path"
    if not marker.is_file():
        raise CheckFailed("缺少 .python_path：模型不照抄命令块时无法自愈")
    exe = marker.read_text(encoding="utf-8").strip()
    if not Path(exe).is_file():
        raise CheckFailed(f".python_path 指向不存在的解释器：{exe}")
    return f"{version}（含裸 python 自愈）"


def c_cli() -> str:
    need(wn("--help"), "--help")
    return "统一 CLI 可用"


def c_skills() -> str:
    present = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}
    missing = [s for s in PRODUCT_SKILLS if s not in present]
    if missing:
        raise CheckFailed(f"缺少技能：{missing}")
    extra = sorted(present - set(PRODUCT_SKILLS))
    note = f"；另有非本产品技能 {len(extra)} 个" if extra else ""
    return f"{len(PRODUCT_SKILLS)} 个齐全{note}"


def c_no_legacy() -> str:
    bad = []
    live = [p for p in SKILLS.glob("webnovel-*/**/*.md") if "backup" not in str(p) and "archive" not in str(p)]
    for path in live + list(RUNTIME.rglob("*.md")) + list(RUNTIME.rglob("*.py")):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for token in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR", "webnovel:", ".claude/"):
            if token in text:
                bad.append(f"{path.name}:{token}")
    if bad:
        raise CheckFailed("残留：" + ", ".join(bad[:5]))
    return "无 Claude Code 专属写法"


# 面向用户输出的命令面：这几处字符串会直接渲染到报告、报错提示或技能建议里。
# 只扫这一圈，是有意为之——references 里的「在 /webnovel-init 阶段」是给模型读的
# 流程编号，不是给人敲的命令，扫进来只会误报。
LEGACY_CMD_SCOPE = (
    "webnovel-runtime/scripts/data_modules/user_report.py",
    "webnovel-runtime/scripts/data_modules/project_status.py",
    "webnovel-runtime/scripts/data_modules/doctor.py",
    "webnovel-runtime/scripts/data_modules/error_catalog.py",
    "webnovel-runtime/scripts/init_project.py",
    "webnovel-runtime/scripts/backup_manager.py",
    "webnovel-runtime/references/author_error_catalog.json",
    "skills/webnovel-init/SKILL.md",
    "skills/webnovel-plan/SKILL.md",
    "skills/webnovel-write/SKILL.md",
    "skills/webnovel-review/SKILL.md",
    "skills/webnovel-query/SKILL.md",
    "skills/webnovel-learn/SKILL.md",
    "skills/webnovel-doctor/SKILL.md",
    "skills/webnovel-dashboard/SKILL.md",
)


def c_no_legacy_commands() -> str:
    """用户看到的命令必须是中文显示名；残留 /webnovel-xxx 会让人照着敲死命令。

    ${NOVEL_SKILLS}/webnovel-xxx 是安装路径，合法，用负向断言排除。
    """
    names = "plan|write|doctor|init|query|review|learn|dashboard"
    pat = re.compile(rf"(?<!\$\{{NOVEL_SKILLS\}})/webnovel-({names})(?![\w/-])")
    bad: list[str] = []
    scanned = 0
    for rel in LEGACY_CMD_SCOPE:
        path = WB_HOME / rel
        if not path.is_file():
            continue
        scanned += 1
        for idx, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            for m in pat.finditer(line):
                bad.append(f"{path.name}:{idx} {m.group(0)}")
    if bad:
        raise CheckFailed(f"残留旧命令名 {len(bad)} 处：" + "；".join(bad[:5]))
    return f"{scanned} 个输出面文件均为中文命令"


# ------------------------------------------------------------------ L2 协议层
def c_agent_calls() -> str:
    hits = 0
    for p in SKILLS.glob("webnovel-*/SKILL.md"):
        if "backup" in p.parent.name or "archive" in str(p):
            continue
        text = p.read_text(encoding="utf-8")
        hits += text.count("`subagent_type` 传 `general-purpose`")
        if "webnovel-writer:" in text:
            raise CheckFailed(f"{p.parent.name} 仍在用命名空间子代理")
    if hits < 5:
        raise CheckFailed(f"子代理调用点只有 {hits} 处，预期 5 处")
    for role in ("context-agent", "reviewer", "data-agent", "deconstruction-agent"):
        if not (RUNTIME / "agents" / f"{role}.md").is_file():
            raise CheckFailed(f"缺少角色定义：{role}.md")
    return f"{hits} 处走 general-purpose，4 份角色文件齐全"


def c_hooks_installed() -> str:
    settings = WB_HOME / "settings.json"
    if not settings.is_file():
        raise FileNotFoundError(settings)
    data = json.loads(settings.read_text(encoding="utf-8"))
    hooks = data.get("hooks", {})
    events = []
    for event in ("SessionStart", "PreToolUse"):
        entries = hooks.get(event) or []
        if "webnovel-runtime/hooks/" in json.dumps(entries, ensure_ascii=False).replace("\\\\", "/"):
            events.append(event)
    if len(events) != 2:
        raise CheckFailed(f"hooks 未完整注册（现有事件：{list(hooks)}）")
    for entry in hooks.get("SessionStart", []):
        matcher = entry.get("matcher")
        if matcher is not None and not all(t in str(matcher) for t in ("startup", "resume")):
            raise CheckFailed(f"SessionStart 的 matcher 语义错误：{matcher}（应为会话来源，不是工具名或通配符）")
    # 超时太短同样会 fail-closed：宿主在钩子超时时直接拦掉工具，不等结果。
    for entries in hooks.values():
        for entry in entries or []:
            for h in entry.get("hooks", []) or []:
                cmd = str(h.get("command", ""))
                if "webnovel-runtime/hooks/" in cmd.replace("\\", "/"):
                    timeout = int(h.get("timeout", 0) or 0)
                    if timeout < 10:
                        raise CheckFailed(f"hooks timeout={timeout}s 太短；冷启动超时会被宿主当作拒绝，拦掉工具")
    return "SessionStart + PreToolUse（matcher 语义正确、超时余量足够）"


def _run_guard(payload: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(py()), "-X", "utf8", str(RUNTIME / "hooks" / "guard_runtime_write.py")],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        timeout=60,
        env=base_env(),
    )


def c_hook_guard_protocol() -> str:
    """按 WorkBuddy 的阻断协议实跑三种 payload。"""
    cases = [
        ({"tool_name": "Write", "tool_input": {"file_path": "D:/书/.story-system/commits/chapter_001.commit.json"}}, 2, True),
        ({"tool_name": "Edit", "tool_input": {"file_path": "D:/书/正文/第0001章.md"}}, 0, False),
        ({"tool_name": "Bash", "tool_input": {"command": "echo x > .webnovel/index.db"}}, 2, True),
    ]
    for payload, want_code, want_deny in cases:
        proc = _run_guard(payload)
        tool = payload["tool_name"]
        if proc.returncode != want_code:
            raise CheckFailed(f"{tool} 退出码 {proc.returncode}，预期 {want_code}：{(proc.stdout + proc.stderr)[:220]}")
        if want_deny:
            try:
                out = json.loads(proc.stdout)
            except json.JSONDecodeError:
                raise CheckFailed(f"{tool} 拒绝时 stdout 不是 JSON：{proc.stdout[:220]}")
            out_hook = out.get("hookSpecificOutput", {})
            if out_hook.get("permissionDecision") != "deny":
                raise CheckFailed(f"{tool} permissionDecision={out_hook.get('permissionDecision')}，预期 deny")
            if not out_hook.get("permissionDecisionReason"):
                raise CheckFailed(f"{tool} 拒绝原因缺失，Agent 拿不到可读提示")
    return "受保护路径→deny / 普通文件→放行 / 绕过命令→deny"


def c_hooks_fail_open() -> str:
    """hooks 命令必须在脚本不存在时静默放行，不能 fail-closed 锁死工具。

    宿主对 PreToolUse 是「钩子失败即拒绝」；旧写法直接执行项目级 runtime 里的
    脚本，工作区被删/挪走后就会把 Bash/Write/Edit 全部拦死。这里从实际写入的
    settings.json 取出命令，验证引导代码在脚本缺失时 exit 0，且脚本存在时
    仍能正确转发 deny 协议（stdin / SystemExit 没被 runpy 弄丢）。
    """
    settings = WB_HOME / "settings.json"
    if not settings.is_file():
        raise FileNotFoundError(settings)
    data = json.loads(settings.read_text(encoding="utf-8"))
    commands: list[str] = []
    for entries in (data.get("hooks") or {}).values():
        for entry in entries or []:
            for hook in entry.get("hooks", []) or []:
                cmd = str(hook.get("command", ""))
                if "webnovel-runtime/hooks/" in cmd.replace("\\", "/") and " -c " in cmd:
                    commands.append(cmd)
    if not commands:
        raise CheckFailed("settings.json 里没有自守卫 hooks 命令（仍是直接执行脚本的旧写法）")

    parts = re.findall(r'"([^"]*)"', commands[0])
    if len(parts) != 3:
        raise CheckFailed(f"hooks 命令结构异常（引号块 {len(parts)} 个）：{commands[0][:160]}")
    py_exe, code, script = parts
    if "isfile" not in code or "runpy" not in code:
        raise CheckFailed("hooks 命令缺少自守卫逻辑（isfile + runpy）")

    # a) 脚本缺失 → exit 0、零输出：绝不能让宿主「失败即拒绝」
    missing = str(WB_HOME / "__wnb_missing_hook__.py")
    proc = subprocess.run(
        [py_exe, "-X", "utf8", "-c", code, missing],
        input="{}", capture_output=True, text=True, timeout=30, env=base_env(),
    )
    if proc.returncode != 0 or proc.stdout.strip():
        raise CheckFailed(
            f"悬空钩子未静默放行（exit {proc.returncode}）：{(proc.stdout + proc.stderr)[:200]}"
        )

    # b) 脚本存在 → deny 协议仍完整转发
    guard = RUNTIME / "hooks" / "guard_runtime_write.py"
    payload = {"tool_name": "Bash", "tool_input": {"command": "echo x > .webnovel/index.db"}}
    proc2 = subprocess.run(
        [py_exe, "-X", "utf8", "-c", code, str(guard)],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True, text=True, timeout=30, env=base_env(),
    )
    if proc2.returncode != 2:
        raise CheckFailed(f"引导器未转发 deny 协议（exit {proc2.returncode}）：{(proc2.stdout + proc2.stderr)[:200]}")
    try:
        decision = json.loads(proc2.stdout)["hookSpecificOutput"]["permissionDecision"]
    except Exception as exc:
        raise CheckFailed(f"引导器输出不是 deny JSON：{proc2.stdout[:200]}（{exc}）")
    if decision != "deny":
        raise CheckFailed(f"引导器 permissionDecision={decision}，预期 deny")

    return "脚本缺失→静默放行；脚本存在→deny 协议正常转发"


def c_hook_gate() -> str:
    """SessionStart 包装器在非网文项目里必须完全静默。"""
    hook = RUNTIME / "hooks" / "wb_session_start.py"
    if not hook.is_file():
        raise FileNotFoundError(hook)
    tmp = Path(tempfile.mkdtemp(prefix="wn-hook-"))
    try:
        env = base_env()
        env["CODEBUDDY_PROJECT_DIR"] = str(tmp)
        proc = subprocess.run([str(py()), "-X", "utf8", str(hook)], capture_output=True, text=True, timeout=60, env=env, cwd=str(tmp))
        if (proc.stdout or "").strip():
            raise CheckFailed(f"非项目目录下仍有输出：{proc.stdout[:200]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "非项目上下文静默"


# ------------------------------------------------------------------ L3 主链层
def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _cleanup_residue(tmp: Path) -> None:
    """
    自检会在临时目录里建书，运行时会顺手写下工作区指针和全局 registry。
    临时目录一删，这两处就会指向不存在的路径，必须一并清掉。
    """
    needle = str(tmp).lower().replace("\\", "/")
    try:
        pointer = WB_HOME / ".webnovel-current-project"
        if pointer.is_file() and needle in pointer.read_text(encoding="utf-8").lower().replace("\\", "/"):
            pointer.unlink()
    except OSError:
        pass

    try:
        reg = WB_HOME / "webnovel" / "workspaces.json"
        if not reg.is_file():
            return
        data = json.loads(reg.read_text(encoding="utf-8"))
        workspaces = data.get("workspaces", {})
        if isinstance(workspaces, dict):
            keep = {
                k: v
                for k, v in workspaces.items()
                if needle not in (str(k) + json.dumps(v, ensure_ascii=False)).lower().replace("\\", "/")
            }
            data["workspaces"] = keep
        last = str(data.get("last_used_project_root") or "")
        if needle in last.lower().replace("\\", "/"):
            data["last_used_project_root"] = ""
        reg.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except (OSError, json.JSONDecodeError):
        pass


def c_write_chain() -> str:
    """
    写章主链的最小可跑版本（不含 LLM 起草与真实子代理）：
    建书 → 合同树 → 写前闸门 → 正文 → 审查流水线 → 提交 → 投影 → 提交后闸门 → 状态推进
    """
    tmp = Path(tempfile.mkdtemp(prefix="wn-chain-"))
    try:
        book = tmp / "自检书"
        need(wn("init", str(book), "自检书", "都市脑洞", cwd=tmp), "init")
        if not (book / ".webnovel" / "state.json").is_file():
            raise CheckFailed("init 未生成 .webnovel/state.json")

        need(
            wn("--project-root", str(book), "story-system", "主角第一次觉醒异能", "--genre", "都市脑洞",
               "--chapter", "1", "--persist", "--emit-runtime-contracts", "--format", "both"),
            "story-system",
        )
        for name in ("MASTER_SETTING.json", "volumes", "chapters"):
            if not (book / ".story-system" / name).exists():
                raise CheckFailed(f"合同树缺 {name}")

        gate = need_json(
            wn("--project-root", str(book), "write-gate", "--chapter", "1", "--stage", "prewrite", "--format", "json"),
            "prewrite gate",
        )
        if not gate.get("ok"):
            raise CheckFailed(f"写前闸门未通过：{[e.get('code') for e in gate.get('errors', [])]}")

        chapter_file = book / "正文" / "第0001章-自检.md"
        chapter_file.parent.mkdir(parents=True, exist_ok=True)
        chapter_file.write_text("第一章 自检\n\n林川醒来时，系统面板亮了。\n", encoding="utf-8")

        review = book / ".webnovel" / "tmp" / "review_results.json"
        _write_json(review, {
            "chapter": 1, "issues": [], "issues_count": 0, "blocking_count": 0,
            "has_blocking": False, "summary": "自检占位，不代表示范审查",
            "review_skipped": True, "review_mode": "minimal",
        })
        metrics = book / ".webnovel" / "tmp" / "review_metrics.json"
        need(
            wn("--project-root", str(book), "review-pipeline", "--chapter", "1",
               "--review-results", str(review), "--metrics-out", str(metrics),
               "--report-file", "审查报告/第1章审查报告.md", "--save-metrics"),
            "review-pipeline",
        )
        if not metrics.is_file():
            raise CheckFailed("review-pipeline 未产出 metrics")

        tmpdir = book / ".webnovel" / "tmp"
        _write_json(tmpdir / "fulfillment_result.json", {
            "chapter": 1, "planned_nodes": [], "covered_nodes": [], "missed_nodes": [], "extra_nodes": [],
        })
        _write_json(tmpdir / "disambiguation_result.json", {"chapter": 1, "pending": []})
        _write_json(tmpdir / "extraction_result.json", {
            "chapter": 1, "accepted_events": [], "state_deltas": [], "entity_deltas": [],
        })
        commit_out = need(
            wn("--project-root", str(book), "chapter-commit", "--chapter", "1",
               "--review-result", str(review),
               "--fulfillment-result", str(tmpdir / "fulfillment_result.json"),
               "--disambiguation-result", str(tmpdir / "disambiguation_result.json"),
               "--extraction-result", str(tmpdir / "extraction_result.json")),
            "chapter-commit",
        )
        if "accepted" not in commit_out:
            raise CheckFailed(f"提交未被 accepted：{commit_out[-300:]}")

        post = need_json(
            wn("--project-root", str(book), "write-gate", "--chapter", "1", "--stage", "postcommit", "--format", "json"),
            "postcommit gate",
        )
        if not post.get("ok"):
            raise CheckFailed(f"提交后闸门未通过：{[e.get('code') for e in post.get('errors', [])]}")

        status = need(wn("--project-root", str(book), "project-status", "--format", "summary"), "project-status")
        if "latest_accepted_chapter: 1" not in status:
            raise CheckFailed(f"状态未推进：{status[:200]}")

        # 负路径：漏掉必须节点时提交必须被判 rejected，而不是照单全收
        book2 = tmp / "拒绝书"
        need(wn("init", str(book2), "拒绝书", "都市脑洞", cwd=tmp), "init(负路径)")
        chapter2 = book2 / "正文" / "第0001章-负路径.md"
        chapter2.parent.mkdir(parents=True, exist_ok=True)
        chapter2.write_text("负路径测试正文。\n", encoding="utf-8")
        t2 = book2 / ".webnovel" / "tmp"
        _write_json(t2 / "review_results.json", {
            "chapter": 1, "issues": [], "issues_count": 0, "blocking_count": 0, "has_blocking": False, "summary": "负路径",
        })
        _write_json(t2 / "fulfillment_result.json", {
            "chapter": 1, "planned_nodes": ["必须节点"], "covered_nodes": [],
            "missed_nodes": ["未完成的必须节点"], "extra_nodes": [],
        })
        _write_json(t2 / "disambiguation_result.json", {"chapter": 1, "pending": []})
        _write_json(t2 / "extraction_result.json", {
            "chapter": 1, "accepted_events": [], "state_deltas": [], "entity_deltas": [],
        })
        negative = need(
            wn("--project-root", str(book2), "chapter-commit", "--chapter", "1",
               "--review-result", str(t2 / "review_results.json"),
               "--fulfillment-result", str(t2 / "fulfillment_result.json"),
               "--disambiguation-result", str(t2 / "disambiguation_result.json"),
               "--extraction-result", str(t2 / "extraction_result.json")),
            "chapter-commit(负路径)",
        )
        if "rejected" not in negative:
            raise CheckFailed(f"漏节点未被拒绝：{negative[-300:]}")

        return "建书→合同→写前闸门→审查→提交(accepted)→投影→提交后闸门→状态推进 全通；漏节点→rejected"
    finally:
        _cleanup_residue(tmp)
        shutil.rmtree(tmp, ignore_errors=True)


def c_resume_and_report() -> str:
    """断点续跑与作者报告是流程收尾依赖的两个命令，移植后最容易失联。"""
    tmp = Path(tempfile.mkdtemp(prefix="wn-resume-"))
    try:
        book = tmp / "续跑书"
        need(wn("init", str(book), "续跑书", "都市脑洞", cwd=tmp), "init")
        ledger = need(
            wn("--project-root", str(book), "run-ledger", "write-resume", "--chapter", "1", "--mode", "default", "--format", "json"),
            "run-ledger write-resume",
        )
        json.loads(ledger)
        report = need(
            wn("--project-root", str(book), "user-report", "--stage", "write", "--chapter", "1", "--format", "text"),
            "user-report",
        )
        if not report.strip():
            raise CheckFailed("user-report 输出为空")
        return "断点续跑 + 作者报告 可用"
    finally:
        _cleanup_residue(tmp)
        shutil.rmtree(tmp, ignore_errors=True)


def c_skill_env_pinned() -> str:
    """已安装技能必须把 env.sh 定位固化成本次安装的绝对路径。

    宿主注入的 WORKBUDDY_CONFIG_DIR 恒为用户级目录、不随工作区变；项目级
    安装若沿用源码里的通用写法，技能第一个 bash 块就会去用户级找 env.sh
    而落空。安装器会在副本里写死路径，这里守住它。
    """
    generic = '. "${WORKBUDDY_CONFIG_DIR:-$HOME/.workbuddy}/webnovel-runtime/env.sh"'
    pinned = f'. "{RUNTIME.as_posix()}/env.sh"'
    if not ENV_SH.is_file():
        raise CheckFailed(f"env.sh 不存在：{ENV_SH}")
    bad: list[str] = []
    total = 0
    for skill in PRODUCT_SKILLS:
        path = SKILLS / skill / "SKILL.md"
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if generic in text:
            bad.append(f"{skill}: 仍是通用写法（项目级会找不到 env.sh）")
        count = text.count(pinned)
        if count == 0:
            bad.append(f"{skill}: 未固化 env.sh 路径")
        total += count
    if bad:
        raise CheckFailed("；".join(bad[:4]))
    return f"{total} 处已固化到 {RUNTIME.as_posix()}"


CHECKS = [
    ("env.sh 可被 bash 正确加载", c_env_sh),
    ("技能 env.sh 定位固化", c_skill_env_pinned),
    ("命令块语法（全量）", c_skill_blocks_syntax),
    ("命令块实跑（只读块）", c_skill_blocks_run),
    ("Python 依赖", c_deps),
    ("统一 CLI", c_cli),
    ("技能安装", c_skills),
    ("无 Claude Code 专属写法", c_no_legacy),
    ("面向用户的命令为中文名", c_no_legacy_commands),
    ("子代理寻址与角色文件", c_agent_calls),
    ("hooks 注册与 matcher 语义", c_hooks_installed),
    ("钩子阻断协议（模拟 payload）", c_hook_guard_protocol),
    ("hooks 自守卫（悬空不锁死工具）", c_hooks_fail_open),
    ("钩子静默门", c_hook_gate),
    ("写章主链（建书→提交→投影）", c_write_chain),
    ("断点续跑与作者报告", c_resume_and_report),
]


def main() -> int:
    print("webnovel for WorkBuddy · 自检")
    print(f"  根目录：{WB_HOME}")
    print(f"  解释器：{py()}\n")

    for name, fn in CHECKS:
        check(name, fn)

    width = max(len(n) for _, n, _ in results) + 2
    failed = skipped = 0
    for status, name, detail in results:
        if status == FAIL:
            failed += 1
        elif status == SKIP:
            skipped += 1
        print(f"  [{status}] {name.ljust(width)} {detail}")

    print()
    if failed:
        print(f"{failed} 项未通过" + (f"，{skipped} 项跳过。" if skipped else "。"))
        return 1
    print("全部通过" + (f"（{skipped} 项因环境跳过）。" if skipped else "。"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
