"""Step 1: call the tool over MCP and show the raw OSV reply beside it."""
import asyncio
import json

import httpx
from mcp import Client

ARGS = {"package": "jinja2", "version": "2.4.1"}


async def main():
    try:
        raw = httpx.post("https://api.osv.dev/v1/query", timeout=10, json={
            "package": {"name": ARGS["package"], "ecosystem": "PyPI"}, "version": ARGS["version"]})
        print("RAW", raw.status_code, raw.text)
    except httpx.HTTPError as error:
        print("RAW request failed:", error)
    async with Client("http://localhost:8000/mcp") as client:
        reply = await client.call_tool("check_package", ARGS)
        print("MCP", json.dumps(reply.structured_content, indent=2))


asyncio.run(main())
