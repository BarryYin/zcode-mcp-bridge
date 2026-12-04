#!/usr/bin/env python3
"""Minimal MCP stdio bridge: expose this machine's ZCode CLI as a codex MCP tool.

ponytail: ~100 lines of stdlib JSON-RPC instead of an SDK dependency. Ceiling =
one-shot child process per call, no streaming, no session reuse. Upgrade path =
keep a persistent `zcode app-server` child and multiplex.
"""
import json
import os
import pwd
import shutil
import subprocess
import sys

HOME = os.environ.get("HOME") or pwd.getpwuid(os.getuid()).pw_dir
ZCODE = os.environ.get("ZCODE_BIN") or shutil.which("zcode") or HOME + "/.local/bin/zcode"
TIMEOUT = int(os.environ.get("ZCODE_TIMEOUT", "1800"))
DEFAULT_CWD = os.environ.get("ZCODE_CWD") or os.getcwd()

# zcode.cjs cannot find its provider config without these when launched from a
# stripped env (codex sandbox), and then dies with "无法定位 CLI ZCode Built-in
# Provider Config". Point it at the app bundles instead of guessing.
BUILTIN_CFG = os.environ.get("ZCODE_BUILTIN_PROVIDER_CONFIG_FILE") or (
    "/Applications/ZCode.app/Contents/Resources/config/provider/zcode-builtin.json")
PERSONAL_CFG = os.environ.get("ZCODE_PERSONAL_PROVIDER_CONFIG_FILE") or (
    HOME + "/.zcode/v2/provider_config.json")


def child_env():
    env = dict(os.environ)
    env["HOME"] = HOME
    env.setdefault("PATH", "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin")
    env.setdefault("ZCODE_BUILTIN_PROVIDER_CONFIG_FILE", BUILTIN_CFG)
    env.setdefault("ZCODE_PERSONAL_PROVIDER_CONFIG_FILE", PERSONAL_CFG)
    return env

TOOL = {
    "name": "ask_zcode",
    "description": (
        "Hand a self-contained task to the local ZCode agent (own skills, browser/computer "
        "use, file and shell access) and get back its final answer. It has NO memory of this "
        "conversation, so spell out every path, value and constraint in the prompt."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "Full self-contained task description."},
            "cwd": {"type": "string", "description": "Working directory; defaults to the server's."},
            "mode": {
                "type": "string",
                "enum": ["yolo", "build", "edit", "plan", "guarded"],
                "description": "Permission mode, default yolo (no approval prompts).",
            },
        },
        "required": ["prompt"],
    },
}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def run_tool(args):
    prompt = (args or {}).get("prompt") or ""
    if not prompt.strip():
        return [{"type": "text", "text": "error: empty prompt"}], True
    cmd = [ZCODE, "-p", prompt]
    cmd += ["--cwd", (args or {}).get("cwd") or DEFAULT_CWD]
    cmd += ["--mode", (args or {}).get("mode") or "yolo"]
    try:
        p = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,  # never let the child steal our JSON-RPC stdin
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            env=child_env(),
        )
    except subprocess.TimeoutExpired:
        return [{"type": "text", "text": f"error: zcode timed out after {TIMEOUT}s"}], True
    out = p.stdout.strip()
    if p.returncode != 0:
        err = (p.stderr or "").strip()[-4000:]
        return [{"type": "text", "text": f"zcode exit {p.returncode}\n{out}\n--- stderr ---\n{err}"}], True
    return [{"type": "text", "text": out or "(zcode returned no text)"}], False


def handle(msg):
    mid = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}

    if method == "initialize":
        ver = params.get("protocolVersion") or "2024-11-05"
        return {"jsonrpc": "2.0", "id": mid,
                "result": {"protocolVersion": ver,
                           "capabilities": {"tools": {}},
                           "serverInfo": {"name": "zcode-bridge", "version": "0.1.0"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": [TOOL]}}
    if method == "tools/call":
        if params.get("name") != TOOL["name"]:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32602, "message": f"unknown tool: {params.get('name')}"}}
        content, is_error = run_tool(params.get("arguments"))
        return {"jsonrpc": "2.0", "id": mid,
                "result": {"content": content, "isError": is_error}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if mid is None:  # notification (initialized, cancelled, ...)
        return None
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": -32601, "message": f"method not found: {method}"}}


def main():
    log(f"[zcode-bridge] up: bin={ZCODE} cwd={DEFAULT_CWD} timeout={TIMEOUT}s")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            log(f"[zcode-bridge] bad json: {line[:200]}")
            continue
        reply = handle(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()