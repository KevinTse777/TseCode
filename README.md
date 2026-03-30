# TseCode

一个面向学习与实验的多能力 coding agent 项目：从最小 agent loop 出发，逐步加入 todo、子代理、技能加载、上下文压缩、任务系统、后台任务、团队协作、协议治理与 worktree 隔离执行。

## 项目亮点

- 清晰的分层：`core / tools / features / storage`
- 渐进式能力演化：`s01 -> s12`
- 可扩展工具注册：统一在 `tools/registry.py` 维护 schema + handler
- 多代理协作：支持 teammate、异步 inbox、plan/shutdown 协议
- 并行隔离执行：支持 task 与 git worktree 绑定

## 目录概览

```text
TseCode/
├─ app.py
├─ config.py
├─ llm/
├─ core/
├─ tools/
├─ features/
├─ skills/
├─ storage/
└─ tests/
```

详细结构与阶段映射见 [TARGET_STRUCTURE.md](./TARGET_STRUCTURE.md)。

## 环境要求

- Python 3.11+
- Git（使用 worktree 能力时需要）

## 快速开始

```bash
git clone <your-repo-url>
cd tsecode

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# 按需修改 .env 中的 API Key / 模型配置
```

启动 CLI：

```bash
python app.py
```

## 配置项

必填：

- `ANTHROPIC_API_KEY`
- `MODEL_ID`

可选：

- `ANTHROPIC_BASE_URL`
- `TSECODE_DIAG`
- `TSECODE_DIAG_SLOW_MS`
- `TSECODE_DIAG_FILE`
- `CONTEXT_COMPACT_THRESHOLD`
- `CONTEXT_COMPACT_KEEP_RECENT`
- `TEAM_IDLE_POLL_INTERVAL`
- `TEAM_IDLE_TIMEOUT`

## 测试

```bash
pytest -q
```

## 简历描述建议

你可以把这个项目描述成：

> 设计并实现了一个可扩展的多代理 Coding Agent Harness，基于统一 Agent Loop 架构，支持工具调用、任务依赖管理、异步后台执行、团队协作协议与 Git Worktree 隔离并行执行。

建议在简历里补上你自己的量化数据（例如任务成功率、平均完成耗时、并发任务吞吐等），说服力会更强。
