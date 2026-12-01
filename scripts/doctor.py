#!/usr/bin/env python3
"""Environment & local AI server doctor for local-ai-tools."""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
GO_BIN = REPO_ROOT / "packages" / "go-core" / "bin" / "lat-core"

PORTS = [
    ("Ollama", 11434),
    ("llama.cpp (llama-server)", 8080),
    ("LM Studio", 1234),
    ("vLLM / OpenAI local", 8000),
    ("Local Tool Playground", 4173),
    ("Remote Control Gateway", 4174),
]


def _version(cmd: list[str]) -> str:
    exe = shutil.which(cmd[0])
    if not exe:
        return "not found"
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=False)
        text = (out.stdout or out.stderr).strip().splitlines()
        return text[0] if text else "installed"
    except OSError:
        return "installed"


def main() -> int:
    print("# Local AI Tools Doctor\n")
    print("## Runtimes")
    print(f"- Python:   {sys.version.split()[0]}")
    print(f"- Go:       {_version(['go', 'version'])}")
    print(f"- Node.js:  {_version(['node', '--version'])}")
    print(f"- Git:      {_version(['git', '--version'])}")
    print(f"- go-core:  {'compiled (' + str(GO_BIN) + ')' if GO_BIN.is_file() else 'not compiled (run `make build-go` for faster scans)'}")

    print("\n## Local AI Ports (127.0.0.1)")
    for name, port in PORTS:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.2)
            open_now = sock.connect_ex(("127.0.0.1", port)) == 0
        status = "LISTENING" if open_now else "offline"
        print(f"- {name:26s} :{port:<5d} -> {status}")

    print("\n## Ready Commands")
    print(f"- MCP (all 40 tools):     python3 {REPO_ROOT / 'packages/py-tools/mcp_server.py'} --root {REPO_ROOT}")
    print(f"- MCP (coding profile):   python3 {REPO_ROOT / 'packages/py-tools/mcp_server.py'} --profile coding --root {REPO_ROOT}")
    print("- Run benchmark:          python3 packages/py-tools/agent_runner.py --bench --model qwen2.5-coder:7b")
    print("- Web Playground (EN/TR): make playground")
    print("- Remote Control Gateway: make remote")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
