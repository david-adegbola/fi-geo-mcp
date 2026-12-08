"""The server's logo, sent in serverInfo.icons so clients such as VS Code can show it.

Embedded as a data URI: it then works over stdio and HTTP alike (VS Code only accepts
icons an HTTP server serves from its own address) and cannot go missing from a wheel.
Same image as mcpb/icon.png and site/assets/apple-touch-icon.png (a test keeps them equal).
"""

from __future__ import annotations

from mcp.types import Icon

ICON_PNG_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAALQAAAC0CAIAAACyr5FlAAACOklEQVR42u3cwQ3CMAxA0dyZg1GYgr2yrrlwRSK0"
    "Ca7zrH/lUPkJCdGk3e6PhLVnn1HOh01bg0NwwAEHHHDAAQcccMABBxxwwAEHHHDAAQccgkNwwAEHHHDAAQcccMAB"
    "BxxwwAEHHHDAITgEBxxwwAEHHHDAAQcccMABBxxwwAEHHIJDcMABBxxwwAEHHHDAAQcccMABBxxwwAEHHIJDcMAB"
    "BxxwwAEHHHDAAQcccMABBxxwwCE4BAcccMABBxxwwAEHHHDAAQcccMABBxyCQ3DAAQcccMABBxxwwAEHHHAsxhER"
    "cMDxpvDNwLEXjhgfOOrjiGMDR00ccd7AUQpHnD1wDG9h0o/Gg8WcyfmwedtHBh+XxxHzx9bhgKMWjlg1Fg8HHFVw"
    "xNqxezjguD6O+MdYPxxwwAEHHHDAAQcccMCRUAYfvjnIgAMOOOCAAw444IADDjj8KwsHHHB4E0xwyNvnZMABhxNv"
    "ZOyKw1nZLDllL/dzdDjc7ONmH3eCuRMMjt+IfPq4fbuHtMMBx3D2DQcccMABBxxwwAEHHHDAAQcccMABBxyCQ3DA"
    "AQcccMABBxxwwAEHHHDAAQcccMAhOAQHHHDAAQcccMABBxxwwAEHHHDAAQcccMAhOOCAAw444IADDjjggAMOOOCA"
    "Aw444IADDsEhOOCAAw444IADDjjggAMOOOCAAw444BAcggMOOOCAAw444IADDjjggAMOOOCAAw444BAccMABBxxw"
    "wAEHHHDAAQcccJToBb9hE0tfziJ1AAAAAElFTkSuQmCC"
)

ICONS = [
    Icon(
        src=f"data:image/png;base64,{ICON_PNG_BASE64}",
        mime_type="image/png",
        sizes=["180x180"],
    )
]
