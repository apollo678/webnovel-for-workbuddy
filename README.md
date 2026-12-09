# webnovel for WorkBuddy

长篇网文创作系统，原生跑在 WorkBuddy 上。初始化设定、规划卷纲、写章、审查、沉淀记忆、查询状态、只读面板，整条链路都在一个地方。

目标只有一个：**写到第 200 章，设定还记得住、伏笔还接得上、大纲还守得住。**

---

## 快速安装（给最终用户）

不需要懂代码。**在 WorkBuddy 的对话里直接说下面这句**，让它跑：

```
git clone --depth 1 https://github.com/apollo678/webnovel-for-workbuddy.git "$HOME/webnovel-wb" && python -X utf8 "$HOME/webnovel-wb/install.py"
```

仓库地址：https://github.com/apollo678/webnovel-for-workbuddy

海外访问慢时可换 Gitee 镜像（把域名换掉即可）。

装完会打印自检结果，最后一行是「全部通过」或「N 项未通过」。

**然后做两件事**：

1. **新开一个对话**（技能清单会在开新对话时重新扫描，不必退出整个应用；万一命令没出现再重启）
2. 打开你**书的文件夹**，输入 `/朕要创建新书` 建书，或 `/写正文 45` 接着写

> 换书就换文件夹：这套技能跟着工作区走，不跟着 `cd` 走。

**想先审代码再装**：`SECURITY.md` 里有三条可执行的自查命令（验无联网、验写入范围、干跑不落盘）。

**更新**：进目录 `git pull`，再跑一次 `python install.py`（幂等，只覆盖它自己的文件，别人的技能不动）。

**不想用命令行**：本仓库打包了 `一键安装.bat`，解压后双击即可；详细白话步骤见 `安装说明.txt`，上手看 `新手指南.md`；想搞清每个命令背后的提示词结构，看 `技能说明书.md`。

---

## 命令一览

| 命令 | 作用 |
|---|---|
| `/朕要创建新书` | 开新书：收集设定、生成项目骨架 |
| `/规划下一卷纲 2` | 出第 2 卷的卷纲、时间线、章纲 |
| `/写正文 46` | 写第 46 章（可加 `--fast` / `--minimal`） |
| `/审稿 40-45` | 复查已发布的章节 |
| `/查设定状态 林川` | 查人物、势力、境界、伏笔现状 |
| `/记住朕的偏好 "对话不超过三句"` | 记住写作偏好，之后每章自动带上 |
| `/体检当前项目` | 只读体检（可加 `--deep`） |
| `/给朕画可视图` | 启动只读进度面板 |

早期英文写法仍可对照：`webnovel-init` → `/朕要创建新书`、`webnovel-plan` → `/规划下一卷纲`、`webnovel-write` → `/写正文`、`webnovel-review` → `/审稿`、`webnovel-query` → `/查设定状态`、`webnovel-learn` → `/记住朕的偏好`、`webnovel-doctor` → `/体检当前项目`、`webnovel-dashboard` → `/给朕画可视图`。

> 命令名取自各技能 `SKILL.md` 里的 `name` 字段；安装目录仍是英文（`skills/webnovel-write/`），改显示名不动路径。

---

## 这是什么

一套面向长篇连载的一致性系统，不是"写完就忘"的一次性生成器。它把"必须记住、不能写崩"的约束变成会自动执行的步骤：动笔前先查资料，写完后把新发生的事实入账、做一致性审查，再把最新状态同步进索引、摘要、长期记忆和面板。

不依赖任何 Claude Code 专有机制：路径、子代理、钩子均按 WorkBuddy 的方式实现。
需要说明的是，有 3 处受宿主能力约束、无法与原版逐项对齐，见文末「已知限制」。

---

## 安装

```bash
python -X utf8 install.py
python -X utf8 verify.py       # 装完自检：13 项应全部 PASS（无 Git Bash 时其中 3 项转 SKIP）
```

install.py 会做四件事，覆盖前都先备份：

1. `runtime/` → `~/.workbuddy/webnovel-runtime`
2. `skills/*` → `~/.workbuddy/skills/`
3. 生成 `~/.workbuddy/webnovel-runtime/env.sh`（写入解析到的 Python 解释器）
4. 把两道护栏钩子合并进 `~/.workbuddy/settings.json`

参数：`--no-hooks` 不动全局配置，`--dry-run` 只解析环境不写盘。

### 自检做什么

`verify.py` 分三层，不是查文件存在，而是查链路能不能跑：

- **环境层**：env.sh 能被 bash 正确 source 且裸 `python` 命中依赖环境；依赖可导入；8 个技能落位；无宿主残留写法
- **协议层**：5 处子代理都走 `general-purpose` 且 4 份角色文件齐全；hooks 已注册且 matcher 语义正确；用模拟 payload 实跑护栏，确认"受保护路径→deny / 普通文件→放行 / 重定向绕过→deny"
- **主链层**：真建一本书，跑完 `合同树 → 写前闸门 → 正文 → 审查流水线 → chapter-commit(accepted) → 投影 → 提交后闸门 → 状态推进`，再验断点续跑与作者报告

没有 Git Bash 的机器上，env.sh、命令块语法、命令块实跑三项会标 SKIP（共 3 项），其余照常跑。


### 环境要求

- Python ≥ 3.10，且能 `import pydantic, filelock, aiohttp`
- 安装器会依次尝试 `NOVEL_PY`、`.venv/`、WorkBuddy 自带解释器、当前解释器，选中第一个依赖齐全的
- 面板功能另需 `fastapi / uvicorn / watchdog`（缺失只影响 `/给朕画可视图`）

---

## 命令

| 命令 | 用途 |
|---|---|
| `/朕要创建新书` | 初始化新书，生成 `.story-system/`、`.webnovel/`、`正文/`、`大纲/`、`设定集/`、`审查报告/` |
| `/规划下一卷纲 1` | 生成第 1 卷卷纲、时间线和章纲，新增设定回写设定集 |
| `/写正文 45` | 写第 45 章并提交（支持 `--fast` / `--minimal`） |
| `/审稿 1-5` | 审查第 1-5 章，产出报告并回写指标 |
| `/查设定状态 萧炎` | 查角色、伏笔、境界、势力、金手指状态 |
| `/记住朕的偏好 "这个钩子有效"` | 把当前会话的成功写法写进项目记忆 |
| `/给朕画可视图` | 起只读面板，看状态、实体图谱、章节正文 |
| `/体检当前项目 --chapter 12` | 只读体检：目录、JSON、SQLite、RAG、依赖、面板产物 |

写章是完整六步：**预检 → 上下文 → 起草 → 审查 → 提交 → 备份**，不许并步、跳步、伪造审查。

---

## 结构

```
product/
├── install.py               # 安装器
├── verify.py                # 安装后自检（含真建一本书跑通预检/体检当前项目）
├── runtime/                 # → ~/.workbuddy/webnovel-runtime
│   ├── env.sh.tmpl          # 安装时渲染成 env.sh
│   ├── agents/              # 4 个角色的定义，由技能以 general-purpose 注入
│   ├── scripts/             # 统一 CLI 与全部业务脚本
│   ├── references/          # 题材画像、审查标准、写作分类库、CSV
│   ├── templates/           # 项目骨架模板
│   ├── dashboard/           # 只读面板（FastAPI）
│   └── hooks/               # 两道护栏：会话状态、状态文件写入拦截
└── skills/                  # → ~/.workbuddy/skills/
    ├── webnovel-init/       # 每个技能自带 references/
    ├── webnovel-plan/
    ├── webnovel-write/
    ├── webnovel-review/
    ├── webnovel-query/
    ├── webnovel-learn/
    ├── webnovel-dashboard/
    └── webnovel-doctor/
```

### 书项目结构（由 init 生成）

```
书名/
├── .story-system/     # 合同、章节提交、事件审计（唯一真源）
├── .webnovel/         # 状态、索引、摘要、备份、长期记忆、日志
├── 正文/
├── 大纲/              # 总纲、卷纲、时间线、章纲
├── 设定集/
└── 审查报告/
```

---

## 几个设计取舍

**为什么变量叫 `NOVEL_ROOT` / `NOVEL_SKILLS`**
WorkBuddy 不向进程注入"插件根"这种东西。路径必须由环境提供，所以 `env.sh` 是唯一入口，每个 bash 块首行都会 source 它。变量为空不会让 shell 直接退出（不写 `${VAR:?}`），只会让后续命令给出可读的路径错误。

**为什么子代理统一用 `general-purpose`**
WorkBuddy 不为"某个插件里的 agent"注册命名空间。技能里改用 `subagent_type: general-purpose`，并在 prompt 第一段强制先读 `agents/<角色>.md` 作为角色定义。效果等价，且不依赖宿主注册机制——写错时是明确的失败，不会静默退化成主流程自己写。

**为什么钩子要做静默门**
会话状态钩子只在当前目录（含祖先）存在 `.webnovel/state.json` 时说话，否则直接退出。否则每一个无关会话都会被灌入一条"没找到书项目"的报错。

**为什么 references 走项目内优先、运行时兜底**
题材画像这类文件，项目里可以放一份覆盖版；没有就用运行时内置的，不再出现"这条路径永远读不到"的哑巴分支。

**为什么技能里 source 的是 `${WORKBUDDY_CONFIG_DIR:-$HOME/.workbuddy}`**
安装位置不是常量。写死 `$HOME/.workbuddy` 在新机器、改过配置目录、或者把产品装到别处时会直接指空，技能的第一个 bash 块就断。`env.sh` 里记录的也是安装时的真实路径，不是默认值。

---

## 环境变量契约

路径覆盖能力都在，只是换成了中性名字（不再沿用 Claude Code 的 `CLAUDE_*`）：

| 变量 | 作用 | 谁设置 |
|---|---|---|
| `WORKBUDDY_CONFIG_DIR` | 宿主配置目录，默认 `~/.workbuddy` | WorkBuddy 注入 |
| `CODEBUDDY_PROJECT_DIR` | 当前工作区（POSIX 形态，env.sh 会转成 `C:/...`） | WorkBuddy 注入 |
| `NOVEL_PROJECT_ROOT` | 显式指定书项目，优先于工作区 | 你 |
| `NOVEL_ROOT` / `NOVEL_SKILLS` | 覆盖运行时/技能安装位置 | 你（一般不用） |
| `NOVEL_PY` | 指定解释器 | 你（装依赖的环境不是自动选中的那个时） |
| `NOVEL_HOOK_TRACE` | `1` 时把钩子触发写入 `runtime/logs/hooks.log` | 你（排查钩子用） |
| `WEBNOVEL_DISABLE_RUNTIME_GUARD_HOOK` | `1` 时临时关掉写保护钩子 | 你（明确知道后果时） |

`webnovel.py --project-root <path>` 与 `webnovel.py use <path>` 同样可指定目标书。

---

## 排障

| 现象 | 处理 |
|---|---|
| 提示"缺少运行时 env.sh" | 重跑 `install.py` |
| `pydantic` 相关 ImportError | `install.py` 没选到合格解释器，设 `NOVEL_PY` 指向已装依赖的环境 |
| `where` 找不到书 | 在书目录里执行，或 `webnovel.py use <书目录>` 绑定一次 |
| 换窗口后定位不到书 | 检查书项目里有没有 `.workbuddy/.webnovel-current-project` 指针；重跑一次 `use` |
| 面板打不开 | 装 `runtime/dashboard/requirements.txt` 的依赖 |
| 想知道钩子到底有没有被触发 | 设 `NOVEL_HOOK_TRACE=1` 后新开一个会话，看 `~/.workbuddy/webnovel-runtime/logs/hooks.log` 有无 `guard` / `session_start` 记录 |

日志在 `<书项目>/.webnovel/logs/run_last.log`，平时不用看。

**钩子生效有前提**：settings.json 的 hooks 在会话启动时加载，改完配置必须新开对话才生效。护栏只拦"直接改 `.story-system/commits/`、`.webnovel/index.db` 这类受保护文件"的行为，正常写正文、改设定集不受影响。

判定的口径是"受保护路径 + 写入意图"，不是"见到重定向就拦"：`cat .webnovel/projection_log.jsonl 2>&1` 这种纯读排查正常放行，只有重定向目标本身落在受保护文件上才拦。

护栏是启发式判断，物理上限见文末「已知限制」最后一段。

---

## 已知限制

这三条不是移植偷懒，是宿主能力边界。知道它们在，比假装不存在强。

**1. 子代理没有工具白名单**
原版每个 agent 在 frontmatter 里写 `tools: Read, Write, Bash`，按白名单授权。WorkBuddy 的 agent 规范明确"工具权限由系统统一分配，不得声明 `tools`"，所以这里只能走 `general-purpose` + 角色文件注入。
结果：**功能等价，隔离性弱于原版**。data-agent 照样能读正文、写三份 artifact（已实测），但它同时握着它并不需要的工具。
缓解：角色正文里写清写入边界；受保护路径由钩子拦；提交环节用 schema 兜底。

**2. 钩子改动要新开会话才生效**
hooks 在会话启动时加载。改完 `settings.json` 必须换一个会话，否则仍是旧配置。`PreToolUse` 已在真实会话验证会被宿主消费、`deny` 与原因都能回传。

**3. 部署是拷贝，不是原生插件挂载**
WorkBuddy 没有面向第三方的本地插件安装入口，安装器把 runtime 与技能拷到 `~/.workbuddy`。换设备或升级要重跑 `install.py` —— 它是幂等的，只覆盖本产品自己的目录，别人的技能不动（旧版本会归档到 `skills-archive-*`）。

另外，护栏靠字符串特征判断写入，绕不过变量拼接（`d=.webnovel; echo x > $d/index.db`）。这是启发式天花板，真正的兜底是 `chapter-commit` 的 schema 校验与 `write-gate` 一致性检查。

---

## 许可

本项目基于 [lingfengQAQ/webnovel-writer](https://github.com/lingfengQAQ/webnovel-writer)（GPL-3.0）改造，遵循 GPL-3.0，详见 `LICENSE` 与 `NOTICE`。
