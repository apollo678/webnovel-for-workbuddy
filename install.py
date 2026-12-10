#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
webnovel for WorkBuddy · 安装器

只装到当前工作区的 .workbuddy/：技能、运行时、护栏都跟着这个工作区走，
不碰用户级技能目录，各工作区互不干扰。

做四件事：
1. 把 runtime/ 拷到工作区 .workbuddy/webnovel-runtime/
2. 把 skills/ 逐个拷到工作区 .workbuddy/skills/，并把 env.sh 的绝对路径固化进
   每份 SKILL.md 副本（让技能自包含，不依赖宿主注入的环境变量）
3. 生成 env.sh（写入解析好的 Python 解释器与安装路径）
4. 把两道护栏 hooks 写进 settings.json：工作区写一份，WorkBuddy 全局
   ~/.workbuddy/settings.json 也写一份（宿主只保证读后者；只写命令文本，
   不往用户级放技能或运行时）。命令自带自守卫：脚本不存在时静默放行，
   不会因为工作区被删而把 Bash/Write/Edit 锁死。

所有覆盖动作都先备份，失败不清空原目录。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNTIME_SRC = HERE / "runtime"
SKILLS_SRC = HERE / "skills"


def _default_user_home() -> Path:
    raw = os.environ.get("WORKBUDDY_CONFIG_DIR")
    if raw:
        matched = re.match(r"^/([A-Za-z])/(.*)$", raw) if os.name == "nt" else None
        if matched:
            return Path(f"{matched.group(1).upper()}:/{matched.group(2)}")
        return Path(raw)
    return Path.home() / ".workbuddy"


# 模块级只是占位值，main() 里一律按当前工作区重设（见 configure_target）。
# _default_user_home() 之后只在两处仍被用到：定位宿主全局 settings.json 与技能清单
# 缓存——那是宿主机制决定的位置，不是本产品的安装目标。
WB_HOME = _default_user_home()
RUNTIME_DST = WB_HOME / "webnovel-runtime"
SKILLS_DST = WB_HOME / "skills"
SKILLS_ARCHIVE = WB_HOME / f"skills-archive-{time.strftime('%Y%m%d-%H%M%S')}"
SETTINGS = WB_HOME / "settings.json"
HOOK_MARKER = "webnovel-runtime/hooks/"
MARKER = ".wb-product.json"
# 源码 SKILL.md 里的通用写法；安装副本会把它替换成绝对路径。
SOURCE_LINE = '. "${WORKBUDDY_CONFIG_DIR:-$HOME/.workbuddy}/webnovel-runtime/env.sh"'

REQUIRED_MODULES = ("pydantic", "filelock", "aiohttp")


def _normalize_ws(raw: str) -> Path:
    """CODEBUDDY_PROJECT_DIR 在 Windows 上是 /f/xxx，转成 F:/xxx 再给 Python 用。"""
    if os.name == "nt":
        matched = re.match(r"^/([A-Za-z])/(.*)$", raw)
        if matched:
            return Path(f"{matched.group(1).upper()}:/{matched.group(2)}")
    return Path(raw)


def configure_target(workspace: str | None) -> str:
    """重设全局目标路径：默认当前工作区，可用 --workspace 显式指定。"""
    global WB_HOME, RUNTIME_DST, SKILLS_DST, SKILLS_ARCHIVE, SETTINGS
    if workspace is None:
        raw = os.environ.get("CODEBUDDY_PROJECT_DIR")
        ws = _normalize_ws(raw) if raw else Path.cwd()
    else:
        ws = Path.cwd() if workspace in (".", "") else _normalize_ws(workspace)
    WB_HOME = (ws / ".workbuddy").resolve()
    label = f"项目级（仅 {ws} 生效）"
    RUNTIME_DST = WB_HOME / "webnovel-runtime"
    SKILLS_DST = WB_HOME / "skills"
    SKILLS_ARCHIVE = WB_HOME / f"skills-archive-{time.strftime('%Y%m%d-%H%M%S')}"
    SETTINGS = WB_HOME / "settings.json"
    return label


def log(msg: str) -> None:
    print(msg, flush=True)


def python_has_deps(exe: Path) -> bool:
    if not exe.is_file():
        return False
    code = "import " + ", ".join(REQUIRED_MODULES) + "; print('ok')"
    try:
        proc = subprocess.run([str(exe), "-c", code], capture_output=True, text=True, timeout=25)
        return proc.returncode == 0 and "ok" in proc.stdout
    except Exception:
        return False


def resolve_python() -> Path:
    candidates: list[Path] = []
    if os.environ.get("NOVEL_PY"):
        candidates.append(Path(os.environ["NOVEL_PY"]).expanduser())
    for rel in (".venv/Scripts/python.exe", ".venv/bin/python"):
        candidates.append(HERE / rel)
    # 优先当前 WB_HOME 下的环境；再退回默认位置的 WorkBuddy 环境
    # （WORKBUDDY_CONFIG_DIR 被改过、或安装到自定义目录时，依赖环境仍可能在默认位置）。
    for home in (WB_HOME, Path.home() / ".workbuddy"):
        candidates.append(home / "binaries" / "python" / "envs" / "default" / "Scripts" / "python.exe")
        candidates.append(home / "binaries" / "python" / "envs" / "default" / "bin" / "python")
    candidates.append(Path(sys.executable))
    if os.name == "nt":
        for name in ("python.exe", "python3.exe"):
            found = shutil.which(name)
            if found:
                candidates.append(Path(found))
    for exe in candidates:
        if python_has_deps(exe):
            return exe
    raise SystemExit(
        "找不到可用的 Python 解释器（需要 pydantic / filelock / aiohttp）。\n"
        "解决方式二选一：\n"
        f"  1) 设 NOVEL_PY 指向已有环境；\n"
        f"  2) 建一个环境：{sys.executable} -m venv {HERE / '.venv'} && "
        f"{HERE / '.venv' / 'Scripts' / 'pip.exe'} install -r {RUNTIME_SRC / 'scripts' / 'requirements.txt'}"
    )


def is_our_install(src: Path) -> bool:
    """同版本的自家安装直接覆盖，不再堆备份目录。"""
    return (src / MARKER).is_file()


def backup_dir(src: Path, archive_root: Path | None = None) -> Path | None:
    """把旧目录挪走。技能必须挪到 skills/ 之外，否则会被当成重复技能注册。"""
    if not src.exists():
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    if archive_root is not None:
        archive_root.mkdir(parents=True, exist_ok=True)
        dst = archive_root / src.name
        if dst.exists():
            dst = archive_root / f"{src.name}-{stamp}"
    else:
        dst = src.with_name(f"{src.name}-backup-{stamp}")
    shutil.move(str(src), str(dst))
    return dst


def write_marker(target: Path) -> None:
    (target / MARKER).write_text(
        json.dumps({"product": "webnovel-for-workbuddy", "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S")}, ensure_ascii=False),
        encoding="utf-8",
    )


def install_runtime() -> None:
    if RUNTIME_DST.exists():
        # 一律改名归档，不删除：宿主的删除保护可能拦截 rmtree，而且留一版旧运行时便于回滚。
        backup = backup_dir(RUNTIME_DST)
        if backup:
            log(f"  旧运行时已归档：{backup}")
    shutil.copytree(RUNTIME_SRC, RUNTIME_DST, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"))
    write_marker(RUNTIME_DST)
    log(f"  运行时 → {RUNTIME_DST}")


def pin_skill_paths(target: Path) -> int:
    """把安装副本里的 env.sh 定位固化成本次安装的绝对路径。

    源码 SKILL.md 保持通用写法，方便分发；但宿主注入的 WORKBUDDY_CONFIG_DIR
    恒为用户级目录、不随工作区变，项目级安装若沿用通用写法，技能第一个 bash
    块就会去用户级找 env.sh 而落空。固化后技能完全自包含，装哪都能跑。
    """
    skill_md = target / "SKILL.md"
    if not skill_md.is_file():
        return 0
    text = skill_md.read_text(encoding="utf-8")
    pinned = f'. "{RUNTIME_DST.as_posix()}/env.sh"'
    text = text.replace(SOURCE_LINE, pinned)
    # 「资源定位」说明里的 ~ 路径也同步成真实位置，免得误导后来读文件的人
    text = text.replace(
        f"~/.workbuddy/skills/{target.name}/",
        f"{SKILLS_DST.as_posix()}/{target.name}/",
    ).replace("~/.workbuddy/webnovel-runtime", RUNTIME_DST.as_posix())
    skill_md.write_text(text, encoding="utf-8")
    return text.count(pinned)


def install_skills() -> list[str]:
    SKILLS_DST.mkdir(parents=True, exist_ok=True)
    installed: list[str] = []
    pinned_total = 0
    for skill_dir in sorted(SKILLS_SRC.iterdir()):
        if not skill_dir.is_dir():
            continue
        target = SKILLS_DST / skill_dir.name
        if target.exists():
            backup = backup_dir(target, SKILLS_ARCHIVE)
            if backup:
                log(f"  旧技能已归档：{backup.name}")
        shutil.copytree(skill_dir, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        pinned_total += pin_skill_paths(target)
        write_marker(target)
        installed.append(skill_dir.name)
    log(f"  技能 → {SKILLS_DST}（{len(installed)} 个）")
    log(f"  env.sh 路径已固化：{pinned_total} 处（不依赖 WORKBUDDY_CONFIG_DIR）")
    return installed


def write_env(py: Path) -> Path:
    tmpl = (RUNTIME_SRC / "env.sh.tmpl").read_text(encoding="utf-8")
    # 安装位置必须写死成实际路径：自定义 WB_HOME 时不能靠 $HOME 默认值猜。
    content = (
        tmpl.replace("__NOVEL_PY__", py.as_posix())
        .replace("__NOVEL_PY_DIR__", py.parent.as_posix())
        .replace("__NOVEL_ROOT__", RUNTIME_DST.as_posix())
        .replace("__NOVEL_SKILLS__", SKILLS_DST.as_posix())
    )
    target = RUNTIME_DST / "env.sh"
    target.write_text(content, encoding="utf-8")
    log(f"  env.sh → {target}")

    # 记一份解释器路径：入口脚本发现自己缺依赖时据此重启，避免模型直接用裸 python 时跑错环境
    marker = RUNTIME_DST / ".python_path"
    marker.write_text(py.as_posix(), encoding="utf-8")
    return target


def _hook_entry(event: str, matcher: str | None, command: str) -> dict:
    entry: dict = {}
    if matcher is not None:
        entry["matcher"] = matcher
    # 5 秒不够：Windows 上冷启动 Python + import 偶尔超过 5s，而 PreToolUse 是
    # fail-closed，钩子一旦超时宿主就直接把工具拦掉（实测踩到过）。给足余量。
    entry["hooks"] = [{"type": "command", "command": command, "timeout": 30}]
    return entry


def _guard_command(py: Path, script_name: str) -> str:
    """生成 hooks 命令：脚本不在时静默放行，绝不 fail-closed。

    宿主对 PreToolUse 是「钩子失败即拒绝」。旧写法直接执行项目级 runtime 里的
    脚本，一旦那个工作区被删/挪走，脚本找不到、钩子报错，Bash/Write/Edit
    会被全部拦死，形成「要装脚本得先跑脚本」的死锁。
    现在先检查文件存在：不存在直接 exit 0；存在才用 runpy 执行，
    stdin / __file__ / SystemExit 都能正确转发，行为与原脚本一致。
    """
    script = (RUNTIME_DST / "hooks" / script_name).as_posix()
    code = (
        "import os,sys,runpy;"
        "p=sys.argv[1];"
        "sys.exit(0) if not os.path.isfile(p) else runpy.run_path(p,run_name='__main__')"
    )
    return f'"{py.as_posix()}" -X utf8 -c "{code}" "{script}"'


def _install_hooks_into(py: Path, settings: Path) -> None:
    # 干净机器上可能还没有 settings.json：直接建一个，避免"安装跳过、自检却报 FAIL"。
    if not settings.exists():
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text("{}\n", encoding="utf-8")
        log(f"  未找到 settings.json，已新建于 {settings.parent}")
    raw = settings.read_text(encoding="utf-8")
    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        # 不能静默跳过：跳过会让 verify 判 FAIL，用户看到"装完了却自检不过"。
        # 把坏文件留证，再从一个空配置继续，保证两侧口径一致。
        broken = settings.with_name(f"settings.json.broken-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(settings, broken)
        log(f"  settings.json 非法（{exc}）；原文件已留证为 {broken.name}，将重建配置")
        data = {}

    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        log(f"  {settings} 的 hooks 字段格式异常，跳过")
        return

    # 清掉本产品以前写入的条目，保证可重复安装
    for event, entries in list(hooks.items()):
        if not isinstance(entries, list):
            continue
        kept = []
        for entry in entries:
            cmds = [h.get("command", "") for h in entry.get("hooks", []) if isinstance(h, dict)]
            if any(HOOK_MARKER in c.replace("\\", "/") for c in cmds):
                continue
            kept.append(entry)
        hooks[event] = kept

    plan = [
        # SessionStart 的 matcher 是会话来源（startup/resume/clear/compact），不是工具名。
        # 不写 "*"（可能永不命中），也不省略（省略究竟是"全匹配"还是"不匹配"没有明确保证），
        # 直接列出全部合法值——两种语义下都能命中。
        ("SessionStart", "startup|resume|clear|compact", _guard_command(py, "wb_session_start.py")),
        ("PreToolUse", "Write|Edit|MultiEdit", _guard_command(py, "guard_runtime_write.py")),
        ("PreToolUse", "Bash", _guard_command(py, "guard_runtime_write.py")),
    ]
    for event, matcher, command in plan:
        hooks.setdefault(event, []).append(_hook_entry(event, matcher, command))

    keep_backup = raw.strip() not in ("", "{}")
    backup = None
    if keep_backup:
        backup = settings.with_name(f"settings.json.backup-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(settings, backup)
    settings.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    suffix = f"（原文件备份：{backup.name}）" if backup else "（新建文件，无需备份）"
    log(f"  hooks 已写入 {settings}{suffix}")


def install_hooks(py: Path) -> None:
    # 宿主一定读用户级 settings.json；项目级 settings.json 是否被读取未证实，
    # 所以两处都写，护栏才不会因为"装到工作区"而悄悄失效。
    targets = [SETTINGS]
    for candidate in (_default_user_home() / "settings.json", Path.home() / ".workbuddy" / "settings.json"):
        if candidate not in targets:
            targets.append(candidate)
    for target in targets:
        _install_hooks_into(py, target)


def invalidate_skill_cache() -> None:
    """
    让技能清单缓存失效。

    宿主会按 checksum 判断技能目录有没有变；但缓存文件不一定在下次开对话时重建，
    所以这里把它改名（不是删除，留个备份），强制下一次扫描重来。
    项目级安装时缓存仍在用户级，两处都要失效。
    """
    homes = {WB_HOME, _default_user_home(), Path.home() / ".workbuddy"}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    done = 0
    for home in homes:
        cache = home / ".skill-list-cache.json"
        if not cache.is_file():
            continue
        stale = cache.with_name(f".skill-list-cache.json.stale-{stamp}-{done}")
        try:
            os.rename(cache, stale)
            done += 1
        except OSError as exc:
            log(f"  技能清单缓存未能重命名（{cache}：{exc}），必要时手动重启 WorkBuddy")
    if done:
        log(f"  技能清单缓存已失效 {done} 处（下次开对话会重建）")


def prune_history(keep_settings: int = 3) -> None:
    """
    每次安装都会留一份 settings 备份与技能归档，久了会堆一堆。
    规则：settings 备份留最近 N 份，技能归档与运行时备份各留最近 1 份，
    其余统一挪进 _wnb-old/（用改名而不是删除：宿主的删除保护会拦批量删除）。
    """
    stale = WB_HOME / "_wnb-old"
    moved = 0
    groups = [
        (sorted(WB_HOME.glob("settings.json.backup-*")), keep_settings),
        (sorted(WB_HOME.glob("skills-archive-*")), 1),
        (sorted(WB_HOME.glob("webnovel-runtime-backup-*")), 1),
        (sorted(WB_HOME.glob("skills-backup-*")), 1),
    ]
    for items, keep in groups:
        for path in items[:-keep] if keep else items:
            stale.mkdir(parents=True, exist_ok=True)
            target = stale / path.name
            if target.exists():
                continue
            os.rename(path, target)
            moved += 1
    log(f"  已归并 {moved} 个历史备份 → {stale}（确认无用后可整目录删除）")


def smoke_test(env: Path, py: Path) -> bool:
    script = RUNTIME_DST / "scripts" / "webnovel.py"
    bash = os.environ.get("CODEBUDDY_CODE_GIT_BASH_PATH") or shutil.which("bash")
    cmd = f'. "{env.as_posix()}" && "$NOVEL_PY" -X utf8 "{script.as_posix()}" --help'
    try:
        proc = subprocess.run(
            [bash, "-lc", cmd] if bash else [str(py), "-X", "utf8", str(script), "--help"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        ok = proc.returncode == 0
        log("  冒烟测试：" + ("通过" if ok else "失败"))
        if not ok:
            log((proc.stderr or proc.stdout)[-600:])
        return ok
    except Exception as exc:  # pragma: no cover
        log(f"  冒烟测试异常：{exc}")
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-hooks", action="store_true", help="不修改 settings.json")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--workspace", metavar="DIR",
        help="显式指定工作区目录（默认取 CODEBUDDY_PROJECT_DIR 或当前目录）",
    )
    ap.add_argument("--prune", action="store_true", help="把安装目录里的历史备份归并到一个目录")
    ap.add_argument(
        "--hooks-only", action="store_true",
        help="只重写 hooks（修复悬空钩子把 Bash/Write/Edit 锁死），不装技能与运行时",
    )
    args = ap.parse_args()

    label = configure_target(args.workspace)

    log("webnovel for WorkBuddy · 安装")
    log(f"  安装模式：{label}")
    log(f"  安装根目录：{WB_HOME}")
    py = resolve_python()
    log(f"  Python：{py}")

    if args.dry_run:
        log("  dry-run：仅解析环境，不写盘")
        return 0

    if args.hooks_only:
        # 被旧版悬空钩子锁死时，Bash/Write/Edit 全不可用；PowerShell 不在
        # PreToolUse 的 matcher 里，可用它跑这一支，把命令换成自守卫版本解锁。
        install_hooks(py)
        log("  hooks 已重写为自守卫版本：脚本不存在时会静默放行，不会再拦死工具。")
        log("  下一步：新开一个对话让 hooks 生效；要在某工作区正式使用，再跑一次完整安装。")
        return 0

    if args.prune:
        prune_history()
        return 0

    WB_HOME.mkdir(parents=True, exist_ok=True)
    install_runtime()
    install_skills()
    env = write_env(py)
    if not args.no_hooks:
        install_hooks(py)
    invalidate_skill_cache()

    ok = smoke_test(env, py)
    log("")
    log("完成。" if ok else "安装完成，但冒烟测试未通过，请检查上面的报错。")
    log("钩子已带自守卫：以后这个工作区被删/挪走，脚本找不到也会静默放行，不会锁死工具。")
    log("下一步：在这个工作区新开一个对话；中文命令只在本工作区可见，换工作区需重新装一次。")
    log(f'想做完整 15 项自检：python -X utf8 "{(HERE / "verify.py").as_posix()}"')
    log("然后在书籍目录里输入 /朕要创建新书 建书，或 /写正文 45 续写。")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
