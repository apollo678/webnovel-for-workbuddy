# 安全与自查

这份文档是给"不敢直接跑陌生人脚本"的人看的。不给承诺，给可验证的事实和命令。

## 一、安装器到底动了什么

`install.py` 只 import 标准库（`argparse / json / os / re / shutil / subprocess / sys / time / pathlib`），**不联网**。

技能与运行时只装到当前工作区的 `.workbuddy/` 下（`--workspace DIR` 可换别的工作区）：

| 位置 | 写什么 |
|---|---|
| `<工作区>/.workbuddy/skills/webnovel-*` | 8 个技能（纯文本 md 与小脚本） |
| `<工作区>/.workbuddy/webnovel-runtime/` | 运行时：Python 脚本、参考库、模板、面板、env.sh |
| `<工作区>/.workbuddy/settings.json` | 合并 hooks 配置（改前自动备份） |
| `~/.workbuddy/settings.json`（WorkBuddy 全局配置） | 同一组 hooks，**只有命令文本**，不含任何技能或运行时文件；命令自带自守卫，脚本不存在时静默放行 |

为什么还要写全局那份：宿主只保证读用户级/全局的 `settings.json`，工作区那份是否被读取未证实。只写 hooks 命令文本，是为了让护栏不会因为「装到工作区」而悄悄失效；技能和运行时一概不往用户级放。

**命令为什么带自守卫**：宿主对 `PreToolUse` 是「钩子失败即拒绝」。旧版命令直接执行项目级 runtime 里的脚本，一旦那个工作区被删/挪走，脚本找不到、钩子报错，Bash/Write/Edit 会被全部拦死。现在命令先检查文件在不在，不在就 `exit 0` 放行；在才用 `runpy` 执行（stdin、退出码、`__file__` 都正确转发）。所以最坏情况只是护栏暂时失效，绝不会锁死工具。

另外一处是文本改写，不是新增文件：安装副本的 `SKILL.md` 会把源码里通用的 `env.sh` 定位行替换成本次安装的绝对路径（8 个技能共 49 处）。原因是宿主注入的 `WORKBUDDY_CONFIG_DIR` 恒为用户级、不随工作区变，不固化路径技能会找不到运行时。

不读、不上传你的任何书稿、文档、聊天记录。它运行时只处理上面这几个位置和它自己被解压的那份源码。

## 二、三条命令，自己验

**1. 验"没有联网代码"**

```bash
grep -rnE "urllib|requests|http[s]?://|socket|ftplib|upload|webhook" install.py verify.py
```

预期：只匹配到注释和文档字符串，没有任何实际请求代码。

**2. 验"写入目标就上面这几处"**

```bash
grep -nE "write_text|copy2|copytree|mkdir|rename" install.py
```

逐行对照 `RUNTIME_DST` / `SKILLS_DST` / `SETTINGS` 三个常量，确认技能、运行时、工作区配置都落在工作区 `.workbuddy/` 下；`_install_hooks_into()` 另外会写 WorkBuddy 全局 `settings.json`（只写 hooks 命令文本），除此之外没有别的写入目标。

**3. 干跑，不落盘**

```bash
python install.py --dry-run
```

只解析环境、打印将要安装的位置，**不改任何文件**。

## 三、卸载

在当前工作区里删掉自己那份（把 `<工作区>` 换成你的书文件夹）：

```bash
rm -rf <工作区>/.workbuddy/skills/webnovel-{init,plan,write,review,query,learn,dashboard,doctor}
rm -rf <工作区>/.workbuddy/webnovel-runtime
```

再打开 WorkBuddy 全局 `~/.workbuddy/settings.json`，删掉 `hooks` 里命令含 `webnovel-runtime/hooks/` 的条目；工作区 `.workbuddy/settings.json` 里的同两条也删掉。

**你的书一个字都不会动**——书在它自己的目录里，跟这些安装目录没有从属关系。

## 四、钩子做了什么、怎么临时关

| 钩子 | 触发 | 行为 |
|---|---|---|
| `guard_runtime_write.py` | 写文件 / 执行命令前 | 只拦"直接改 `.story-system/commits/`、`.webnovel/index.db` 等受保护文件"，其余放行 |
| `wb_session_start.py` | 会话开始 | 只有当前目录（含祖先）有 `.webnovel/state.json` 时才输出，否则完全静默 |

临时关闭（明确知道后果时）：

```bash
export WEBNOVEL_DISABLE_RUNTIME_GUARD_HOOK=1
```

**已经被旧版钩子锁死怎么办**（Bash / Write / Edit 全被拦）：用 **PowerShell** 执行下面这句——它不在 `PreToolUse` 的 matcher 范围内，所以不会被拦：

```powershell
python -X utf8 "$HOME/webnovel-wb/install.py" --hooks-only
```

它只重写 hooks、不装技能与运行时；新的自守卫命令在脚本缺失时直接放行，工具立刻恢复。改完新开一个对话生效。

## 五、依赖

运行需要 `pydantic / filelock / aiohttp`（面板另需 `fastapi / uvicorn / watchdog`）。

安装器会依次找：`NOVEL_PY` → 仓库 `.venv` → WorkBuddy 自带解释器 → 系统 `python`，选第一个依赖齐全的。找不到会停下来告诉你命令，**不会偷偷装包**。

## 六、为什么命令里用 `--depth 1`

克隆快、省流量。但如果你想看完整历史：

```bash
git clone https://github.com/apollo678/webnovel-for-workbuddy.git
cd webnovel-for-workbuddy && git log --stat
```

**不要**用 `--depth 1` 来判断这个项目有没有隐藏行为——想看历史就别加这个参数。

## 七、与上游的关系

基于 [lingfengQAQ/webnovel-writer](https://github.com/lingfengQAQ/webnovel-writer)（GPL-3.0）改造，遵循 GPL-3.0，见 `LICENSE` 与 `NOTICE`。

核心引擎 `runtime/scripts/data_modules/` 共 155 个 Python 文件：**143 个与上游逐字节一致**，12 个有改动（路径适配、题材参考回退、会话钩子入口、以及对应测试）。改动处都能用 `git diff` 对照上游核。

## 八、分发时的义务（给你自己看的）

GPL-3.0 不禁止收费，但**分发**（发给学员、客户、朋友）时必须：

1. 一并提供完整源代码（本仓库或同版本的 zip）
2. 保留 `LICENSE`（GPL-3.0 全文）与 `NOTICE`（原作者署名）
3. 你基于它做的修改，同样以 GPL-3.0 发布

**只自己用、不往外发**，不受这些约束。
