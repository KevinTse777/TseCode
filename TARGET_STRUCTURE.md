# TseCode Target Structure

这份文档记录 `TseCode` 的架构目标与当前落地状态。

核心约束：**`features/` 目录保持扁平，不再新增二级子目录**。每个阶段能力对应一个或少量文件，按 `s01 -> s12` 逐步演进。

## 设计原则

- 保留原项目 `s01 -> s12` 的能力引入顺序
- 先最小可运行，再逐步增强
- 一项能力一个模块，避免主循环膨胀
- `features/` 只放平铺文件，不做 `features/x/` 目录分层

## 目标目录（当前风格）

```text
TseCode/
├─ app.py
├─ config.py
├─ llm/
│  └─ client.py
├─ core/
│  ├─ loop.py
│  └─ diagnostics.py
├─ tools/
│  ├─ bash_tool.py
│  ├─ file_tools.py
│  └─ registry.py
├─ features/
│  ├─ todo.py
│  ├─ runner.py            # subagent
│  ├─ loader.py            # skill loading
│  ├─ context_compact.py   # s06
│  ├─ task_system.py       # s07
│  ├─ background_tasks.py  # s08
│  ├─ team_bus.py          # s09
│  ├─ team_protocols.py    # s10
│  ├─ autonomous_team.py   # s11
│  └─ worktree_isolation.py# s12
├─ skills/
│  └─ */SKILL.md
├─ tests/
│  ├─ test_todo_loop.py
│  ├─ test_task_system.py
│  ├─ test_background_tasks.py
│  ├─ test_team_bus.py
│  ├─ test_team_protocols.py
│  └─ test_worktree_isolation.py
└─ storage/
   ├─ .tasks/
   ├─ .team/
   │  └─ inbox/
   ├─ .worktrees/
   └─ .transcripts/
```

## 当前已实现（代码已存在）

- `app.py`：CLI 入口，维护会话 history
- `config.py`：集中管理 `settings`、system prompt、技能目录
- `llm/client.py`：创建并导出 LLM client
- `core/loop.py`：主循环（工具调度、todo 提醒、context compact 接入）
- `core/diagnostics.py`：时延与调用日志
- `tools/bash_tool.py`：bash 执行与安全拦截
- `tools/file_tools.py`：读/写/编辑文件
- `tools/registry.py`：工具 schema 与 handler 注册
- `features/todo.py`：todo 管理
- `features/runner.py`：subagent 执行
- `features/loader.py`：skill 加载
- `features/context_compact.py`：三层上下文压缩（micro + auto + manual trigger）
- `features/task_system.py`：任务系统（JSON 持久化 + 依赖图）
- `features/background_tasks.py`：后台任务（异步执行 + 结果通知注入）
- `features/team_bus.py`：团队系统（持久化队友 + JSONL 收件箱）
- `features/team_protocols.py`：团队协议（shutdown 握手 + plan 审批）
- `features/autonomous_team.py`：自治参数与身份重注入（idle poll + auto-claim）
- `features/worktree_isolation.py`：worktree 隔离执行（index + events + task 绑定）
- `tools/registry.py`：已注册 `task_create/task_update/task_list/task_get` 四个任务工具
- `tools/registry.py`：已注册 `background_run/check_background` 两个后台任务工具
- `tools/registry.py`：已注册 `spawn_teammate/list_teammates/send_message/read_inbox/broadcast` 五个团队工具
- `tools/registry.py`：已注册 `shutdown_request/shutdown_response/plan_approval` 三个协议工具
- `tools/registry.py`：已注册 `idle/claim_task` 两个自治工具
- `tools/registry.py`：已注册 `task_bind_worktree` 和 `worktree_*` 隔离执行工具
- `tests/test_task_system.py`：任务依赖与解锁行为回归测试
- `tests/test_background_tasks.py`：后台任务与通知注入回归测试
- `tests/test_team_bus.py`：团队消息与 inbox 注入回归测试
- `tests/test_team_protocols.py`：协议请求-响应状态机回归测试
- `tests/test_worktree_isolation.py`：worktree 生命周期与任务绑定回归测试

## 分层职责

### 根目录

- `app.py`：交互启动与单轮输入
- `config.py`：全局配置与 system prompt 组装

### `llm/`

- `client.py`：模型客户端初始化，不承载业务逻辑

### `core/`

- `loop.py`：agent loop 主状态机
- `diagnostics.py`：诊断打点与性能统计

### `tools/`

- `bash_tool.py`：命令执行
- `file_tools.py`：文件工具
- `registry.py`：工具协议层（schema + handler）

### `features/`（扁平）

- `todo.py` 对应 `s03`
- `runner.py` 对应 `s04`
- `loader.py` 对应 `s05`
- `context_compact.py` 对应 `s06`
- `task_system.py` 对应 `s07`
- `background_tasks.py` 对应 `s08`
- `team_bus.py` 对应 `s09`
- `team_protocols.py` 对应 `s10`
- `autonomous_team.py` 对应 `s11`
- `worktree_isolation.py` 对应 `s12`

### `storage/`

持久化运行数据，不与代码混放。

- `.tasks/`：任务状态
- `.team/`：团队协作状态与收件箱
- `.worktrees/`：worktree 元信息
- `.transcripts/`：上下文压缩前的对话存档

## 12 阶段映射（按扁平文件推进）

### s01 Agent Loop

- `app.py`
- `config.py`
- `llm/client.py`
- `core/loop.py`
- `tools/bash_tool.py`

### s02 Tool Use

- `tools/file_tools.py`
- `tools/registry.py`

### s03 TodoWrite

- `features/todo.py`

### s04 Subagent

- `features/runner.py`

### s05 Skill Loading

- `features/loader.py`

### s06 Context Compact

- `features/context_compact.py`

### s07 Task System（已实现）

- `features/task_system.py`
- `storage/.tasks/`

### s08 Background Tasks（已实现）

- `features/background_tasks.py`

### s09 Agent Teams（已实现）

- `features/team_bus.py`
- `storage/.team/`

### s10 Team Protocols（已实现）

- `features/team_protocols.py`

### s11 Autonomous Agents（已实现）

- `features/autonomous_team.py`

### s12 Worktree Isolation（已实现）

- `features/worktree_isolation.py`
- `storage/.worktrees/`

## 后续演进约束

- 新能力优先增量接入 `core/loop.py`，稳定后再抽象
- 不回退到“单文件堆叠”
- 不在 `features/` 下新建子目录
- 文档与代码同步更新，避免“目标结构”和真实结构长期偏离
