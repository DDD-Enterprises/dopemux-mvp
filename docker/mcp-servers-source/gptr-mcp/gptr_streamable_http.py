#!/usr/bin/env python3
"""Run GPT Researcher MCP on streamable HTTP.

Bypasses gptr-mcp/server.py Docker autodetection, which always forces SSE.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

server_dir = Path("/app/gptr-mcp")
sys.path.insert(0, str(server_dir))
spec = importlib.util.spec_from_file_location("gptr_mcp_server", server_dir / "server.py")
if spec is None or spec.loader is None:
    raise RuntimeError("Unable to load /app/gptr-mcp/server.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

port = int(os.getenv("MCP_SERVER_PORT", "3009"))
module.mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
