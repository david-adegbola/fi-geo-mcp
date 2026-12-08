"""The logo sent in serverInfo.icons."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from fi_geo_mcp.branding import ICON_PNG_BASE64

ROOT = Path(__file__).resolve().parents[1]


def test_embedded_icon_is_the_published_logo() -> None:
    png = base64.b64decode(ICON_PNG_BASE64)
    assert png.startswith(b"\x89PNG")
    assert png == (ROOT / "mcpb" / "icon.png").read_bytes()
    assert png == (ROOT / "site" / "assets" / "apple-touch-icon.png").read_bytes()


def test_initialize_reply_carries_the_icon() -> None:
    """What a client like VS Code receives when it starts the server over stdio."""
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    proc = subprocess.run(
        [sys.executable, "-m", "fi_geo_mcp.server", "--transport", "stdio"],
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        timeout=60,
        cwd=tempfile.gettempdir(),
    )
    reply = json.loads(proc.stdout.splitlines()[0])
    info = reply["result"]["serverInfo"]
    assert info["icons"] == [
        {
            "src": f"data:image/png;base64,{ICON_PNG_BASE64}",
            "mimeType": "image/png",
            "sizes": ["180x180"],
        }
    ]
