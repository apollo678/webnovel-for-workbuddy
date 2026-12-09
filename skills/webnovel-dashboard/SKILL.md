---
name: webnovel-dashboard
description: 启动只读小说管理面板，查看项目状态、实体图谱与章节内容。
allowed-tools: Bash Read
---

> **资源定位**：本技能安装在 `~/.workbuddy/skills/webnovel-dashboard/`，下文所有 `references/...` 路径都相对该目录；脚本与运行时资源走 `${NOVEL_ROOT}`（即 `~/.workbuddy/webnovel-runtime`）。
> **边界**：当前目录（含祖先）没有 `.webnovel/state.json` 时，直接告诉用户"这里不是书项目"并停下；不要用 Glob/搜索去磁盘上找其他书，也不要把别的书当成当前项目。

# Webnovel Dashboard

## 目标

- 在本地启动只读 Web 面板，查看创作进度、设定词典、关系图谱、章节内容与追读力数据。
- 暴露 Story Runtime 主链状态：`/api/story-runtime/health`、latest commit、fallback 情况。
- 可监听 `.webnovel/` 变化，但不修改任何项目文件。

## 执行流程

### Step 1：确认环境与模块目录

```bash
. "${WORKBUDDY_CONFIG_DIR:-$HOME/.workbuddy}/webnovel-runtime/env.sh"
export WORKSPACE_ROOT="${NOVEL_WORKSPACE:-$PWD}"

if [ -z "${NOVEL_ROOT}" ] || [ ! -d "${NOVEL_ROOT}/dashboard" ]; then
  echo "ERROR: 未找到 dashboard 模块: ${NOVEL_ROOT}/dashboard" >&2
  exit 1
fi

export DASHBOARD_DIR="${NOVEL_ROOT}/dashboard"
export SCRIPTS_DIR="${NOVEL_ROOT}/scripts"
```

### Step 2：解析项目根目录

```bash
. "${WORKBUDDY_CONFIG_DIR:-$HOME/.workbuddy}/webnovel-runtime/env.sh"
export PROJECT_ROOT="$(python "${SCRIPTS_DIR}/webnovel.py" --project-root "${WORKSPACE_ROOT}" where)"
echo "项目路径: ${PROJECT_ROOT}"
```

`PROJECT_ROOT` 必须解析成功。

### Step 3：校验前端产物与依赖

```bash
. "${WORKBUDDY_CONFIG_DIR:-$HOME/.workbuddy}/webnovel-runtime/env.sh"
# env.sh 已把 NOVEL_ROOT 放进 PYTHONPATH（Windows 用分号分隔），这里只在缺失时兜底
case "${PYTHONPATH:-}" in
  *"${NOVEL_ROOT}"*) ;;
  *) export PYTHONPATH="${NOVEL_ROOT}${PYTHONPATH:+;${PYTHONPATH}}" ;;
esac

if [ ! -f "${DASHBOARD_DIR}/frontend/dist/index.html" ]; then
  echo "ERROR: 缺少前端构建产物 ${DASHBOARD_DIR}/frontend/dist/index.html（dist 应随运行时打包，确认运行时完整安装）" >&2
  exit 1
fi
```

不默认安装依赖。仅当 Step 4 因缺依赖启动失败时，提示用户手动执行：

```bash
. "${WORKBUDDY_CONFIG_DIR:-$HOME/.workbuddy}/webnovel-runtime/env.sh"
python -m pip install -r "${DASHBOARD_DIR}/requirements.txt"
```

### Step 4：启动 Dashboard

```bash
. "${WORKBUDDY_CONFIG_DIR:-$HOME/.workbuddy}/webnovel-runtime/env.sh"
python -m dashboard.server --project-root "${PROJECT_ROOT}"
```

不自动打开浏览器时加 `--no-browser`；自定义端口加 `--port 9000`。

启动后优先确认接口可用：`/api/story-runtime/health`、`/api/preflight`。

## 成功标准

- Dashboard 进程已启动并输出可访问 URL；页面显示项目数据（章节列表、实体图谱等）。

## 失败恢复

| 故障 | 恢复方式 |
|------|---------|
| 启动报缺依赖 | 手动 `pip install -r "${DASHBOARD_DIR}/requirements.txt"`，检查 Python 版本与网络 |
| 前端 `dist/` 缺失 | 确认运行时完整安装，dist 应随运行时打包 |
| 项目根解析失败 | 检查 `.webnovel/state.json` 是否存在，确认 `WORKSPACE_ROOT` 正确 |
| 端口占用 | 用 `--port <其他端口>` 或关闭占用进程 |
| 页面空白/数据缺失 | 确认 `.webnovel/` 下有 state.json、index.db 等数据文件 |

## 安全边界

- 纯只读面板，不提供修改接口，不修改任何项目文件。
- 文件访问限制在 `PROJECT_ROOT` 范围内，默认仅监听 localhost。
