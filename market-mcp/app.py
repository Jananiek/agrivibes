"""Root ASGI entry point for hosts that look for app.py (for example Vercel)."""

from market_mcp.asgi import app

__all__ = ["app"]
