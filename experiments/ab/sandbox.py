#!/usr/bin/env python3
"""The agent's only shell, as a one-tool MCP server: every command runs under bubblewrap with no network,
a read-only system and only the run's own directory mounted. usage: sandbox.py BASE REPO"""
import json, subprocess, sys

def command(base, repo, cmd):
    w = ["bwrap", "--unshare-all", "--die-with-parent", "--clearenv", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
         "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
         "--bind", repo, repo, "--ro-bind", base + "/bin", base + "/bin", "--bind", base + "/tele", base + "/tele", "--chdir", repo,
         "--setenv", "PATH", base + "/bin:/usr/bin", "--setenv", "HOME", "/tmp", "--setenv", "PMAP_TELEMETRY_DIR", base + "/tele",
         "--setenv", "PYTHONDONTWRITEBYTECODE", "1"]
    try:
        p = subprocess.run(w + ["/usr/bin/bash", "-c", cmd], capture_output=True, text=True, errors="replace", timeout=60, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired: return "timed out after 60 s", True
    out = (p.stdout + p.stderr)[:30000]
    return (out if not p.returncode else f"{out}\n[exit {p.returncode}]") or "(no output)", bool(p.returncode)

def serve(base, repo):
    for line in sys.stdin:
        q = json.loads(line); m = q.get("method"); i = q.get("id")
        if i is None: continue
        if m == "initialize": r = {"protocolVersion": q["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "sh", "version": "1"}}
        elif m == "tools/list": r = {"tools": [{"name": "run", "description": "Run a bash command in the project directory.", "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}]}
        elif m == "tools/call":
            text, bad = command(base, repo, q["params"]["arguments"].get("command", ""))
            r = {"content": [{"type": "text", "text": text}], "isError": bad}
        else: r = {}
        print(json.dumps({"jsonrpc": "2.0", "id": i, "result": r}), flush=True)

if __name__ == "__main__":
    serve(sys.argv[1], sys.argv[2])
