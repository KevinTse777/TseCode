# TseCode Target Structure

这份文档记录 `TseCode` 这个项目的目标目录结构。

目标不是一开始就把所有功能一次性写完，而是按照原项目的 12 个阶段逐步演进，同时始终保持“按功能拆文件”的结构。

## 设计原则

- 保留原项目 `s01 -> s12` 的能力引入顺序
- 从第一阶段开始就拆模块，不走单文件堆叠
- 每一阶段只新增一个核心机制
- 先保证最小可运行，再继续扩展

## 目标目录

```text
TseCode/
├─ app.py
├─ config.py
├─ llm/
│  └─ client.py
├─ core/
│  ├─ loop.py
│  ├─ message_state.py
│  └─ tool_dispatch.py
├─ tools/
│  ├─ bash_tool.py
│  ├─ file_tools.py
│  ├─ registry.py
│  └─ schemas.py
├─ features/
│  ├─ todo/
│  │  ├─ manager.py
│  │  └─ tool.py
│  ├─ subagent/
│  │  └─ runner.py
│  ├─ skills/
│  │  └─ loader.py
│  ├─ compact/
│  │  ├─ micro.py
│  │  └─ auto.py
│  ├─ tasks/
│  │  └─ manager.py
│  ├─ background/
│  │  └─ manager.py
│  ├─ team/
│  │  ├─ message_bus.py
│  │  ├─ teammate_manager.py
│  │  └─ protocols.py
│  └─ worktree/
│     ├─ manager.py
│     └─ events.py
└─ storage/
   ├─ .tasks/
   ├─ .team/
   │  └─ inbox/
   ├─ .worktrees/
   └─ .transcripts/
```

## 每层职责

### 根目录

- `app.py`
  交互入口，负责 REPL 或主程序启动。
- `config.py`
  统一管理 `settings`、模型名、工作目录、API 配置和系统提示。

### `llm/`

- `client.py`
  负责创建和导出 LLM client，不承担业务逻辑。

### `core/`

- `loop.py`
  放 agent loop 主循环。
- `message_state.py`
  后续放消息历史、上下文状态等抽象。
- `tool_dispatch.py`
  后续放工具分发逻辑，让“新增工具不改主循环”。

### `tools/`

- `bash_tool.py`
  shell 命令执行。
- `file_tools.py`
  文件读写编辑。
- `registry.py`
  汇总工具 schema 和 handler。
- `schemas.py`
  放工具定义，避免 schema 散落各处。

### `features/`

这里放随阶段逐步加入的能力模块。

- `todo/`
  对应 `s03`
- `subagent/`
  对应 `s04`
- `skills/`
  对应 `s05`
- `compact/`
  对应 `s06`
- `tasks/`
  对应 `s07`
- `background/`
  对应 `s08`
- `team/`
  对应 `s09-s11`
- `worktree/`
  对应 `s12`

### `storage/`

持久化运行时数据，不和代码逻辑混在一起。

- `.tasks/`
  任务 JSON
- `.team/`
  团队配置与收件箱
- `.worktrees/`
  worktree 索引与事件
- `.transcripts/`
  压缩前的对话存档

## 12 个阶段如何落到这个结构上

### s01 Agent Loop

先只使用这些文件：

```text
TseCode/
├─ app.py
├─ config.py
├─ llm/client.py
├─ core/loop.py
└─ tools/bash_tool.py
```

目标：只支持 `bash`，跑通最小 agent loop。

### s02 Tool Use

新增：

- `tools/file_tools.py`
- `tools/registry.py`
- `core/tool_dispatch.py`

目标：加入 `read_file`、`write_file`、`edit_file`，并引入 dispatch map。

### s03 TodoWrite

新增：

- `features/todo/manager.py`
- `features/todo/tool.py`

目标：让 agent 有计划跟踪能力。

### s04 Subagent

新增：

- `features/subagent/runner.py`

目标：把大任务拆给独立上下文的子 agent。

### s05 Skill Loading

新增：

- `features/skills/loader.py`

目标：按需加载知识，不把所有说明硬塞到 system prompt。

### s06 Context Compact

新增：

- `features/compact/micro.py`
- `features/compact/auto.py`

目标：清理旧工具结果，并在上下文过大时自动压缩。

### s07 Task System

新增：

- `features/tasks/manager.py`
- `storage/.tasks/`

目标：任务持久化到磁盘，支持依赖关系。

### s08 Background Tasks

新增：

- `features/background/manager.py`

目标：慢任务后台运行，主循环继续推进。

### s09 Agent Teams

新增：

- `features/team/message_bus.py`
- `features/team/teammate_manager.py`
- `storage/.team/`

目标：让队友成为持久化 agent，而不是一次性 subagent。

### s10 Team Protocols

新增：

- `features/team/protocols.py`

目标：为关机、计划审批等协作行为建立统一协议。

### s11 Autonomous Agents

继续扩展：

- `features/team/teammate_manager.py`

目标：队友进入 idle 后能自己扫描任务并认领工作。

### s12 Worktree Isolation

新增：

- `features/worktree/manager.py`
- `features/worktree/events.py`
- `storage/.worktrees/`

目标：任务绑定独立 worktree，做到并行执行互不污染。

## 当前状态和后续方向

当前 `TseCode` 已经有了第一批基础文件：

- `app.py`
- `config.py`
- `llm/client.py`
- `core/loop.py`
- `tools/bash_tool.py`
- `tools/file_tools.py`
- `tools/registry.py`

这说明项目已经开始朝“分文件版 agent harness”演进了。

后面继续做时，优先保持两点：

- 不要为了提前铺结构，把后续阶段逻辑一次性写完
- 每新增一个能力，都把它放到对应模块目录里
