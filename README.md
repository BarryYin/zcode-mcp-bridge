# zcode-mcp-bridge

Minimal MCP stdio bridge (~130 lines, zero dependencies, Python 3 stdlib only) that exposes a
local [ZCode](https://zcode.ai) CLI agent as a standard MCP tool, so any MCP client — e.g.
OpenAI Codex CLI — can hand tasks to it.

**English** | [中文说明](#中文说明)

## How it works

`server.py` implements the MCP JSON-RPC handshake over stdio by hand (no SDK) and spawns a
one-shot `zcode -p <prompt>` child process per tool call, returning its final answer as the
tool result. It also fixes the provider-config env vars that ZCode needs when launched from a
stripped sandbox environment.

```
MCP client (codex) ⇄ stdio JSON-RPC ⇄ server.py ⇄ zcode -p <prompt> ⇄ ZCode agent
```

## Install

```bash
pipx install .   # or just run server.py directly
```

No dependencies beyond Python 3.8+.

## Use with Codex CLI

`~/.codex/config.toml`:

```toml
[mcp_servers.zcode]
command = "python3"
args = ["/path/to/zcode-mcp-bridge/server.py"]
```

Then call the `ask_zcode` tool from codex:

```
ask_zcode(prompt="Run the test suite in /path/to/repo and summarize failures", cwd="/path/to/repo")
```

### Tool: `ask_zcode`

| Param  | Type   | Description                                          |
|--------|--------|------------------------------------------------------|
| prompt | string | Full self-contained task (the agent has no memory of your conversation) |
| cwd    | string | Working directory (defaults to server's cwd)         |
| mode   | string | Permission mode: `yolo`(default) / `build` / `edit` / `plan` / `guarded` |

### Environment

| Var | Default | Description |
|-----|---------|-------------|
| `ZCODE_BIN` | `~/.local/bin/zcode` | ZCode CLI binary path |
| `ZCODE_TIMEOUT` | `1800` | Per-call timeout in seconds |
| `ZCODE_CWD` | server's cwd | Default working directory |
| `ZCODE_BUILTIN_PROVIDER_CONFIG_FILE` | app bundle path | Provider config fix for sandboxed launches |

## Design notes

Deliberately boring: one-shot child per call, no streaming, no session reuse — the whole thing
is readable in one sitting. Upgrade path if you need concurrency: keep a persistent
`zcode app-server` child and multiplex requests.

## 中文说明

极简 MCP stdio 桥（约 130 行，仅用 Python 标准库，零依赖）：把本机的 ZCode CLI 代理封装成标准
MCP 工具，让 codex 等任意 MCP 客户端可以把任务转交给本机 ZCode agent 执行并取回结果。

- 每次工具调用起一个一次性 `zcode -p <prompt>` 子进程，拿最终回答作为工具结果返回
- 顺手修掉沙箱环境下 ZCode 找不到 provider 配置的环境变量问题
- 无流式、无会话复用，刻意保持简单；需要并发时升级路径是常驻 `zcode app-server` 子进程做多路复用

## License

MIT
