"""Start the MCP server for Claude desktop (plan stage 42b). Claude desktop runs:
    <interface env>\\Scripts\\python.exe <program folder>\\mlip_mcp.py
The Workbench must be open with Tools > Claude Desktop Link switched on.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")      # JSON-RPC lines are UTF-8 whatever the console code page
    sys.stdin.reconfigure(encoding="utf-8")

from core.control.mcp_server import main  # noqa: E402

main()
