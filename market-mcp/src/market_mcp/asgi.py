"""ASGI app for hosting the live server behind uvicorn or a platform such as Vercel.

uv run uvicorn market_mcp.asgi:app --port 8002
"""

from dotenv import find_dotenv, load_dotenv

from market_mcp.config import get_settings
from market_mcp.server import create_server

# Read .env from the working directory when there is one. Platform variables win.
load_dotenv(find_dotenv(usecwd=True))

app = create_server(get_settings().data_file).http_app(
    stateless_http=True,
    json_response=True,
)