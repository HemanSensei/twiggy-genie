
import os
import asyncio
import httpx

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BASE_URL = os.getenv(
    "TWIGGY_API_URL", "http://127.0.0.1:8000"
).rstrip("/")

MCP_URL = f"{BASE_URL}/mcp/"


class TwiggyMCPClient:

    def __init__(self, token: str):
        self.token = token

    def headers(self):
        return {
            "Authorization": f"Bearer {self.token}"
        }

    async def list_tools(self):
        async with httpx.AsyncClient(
            headers=self.headers(),
            timeout=30.0
        ) as http_client:

            async with streamable_http_client(
                MCP_URL,
                http_client=http_client
            ) as (read, write):

                async with ClientSession(read, write) as session:
                    await session.initialize()

                    result = await session.list_tools()

                    return [
                        tool.model_dump(mode="json")
                        for tool in result.tools
                    ]

    async def call_tool(self, name, arguments=None):
        async with httpx.AsyncClient(
            headers=self.headers(),
            timeout=30.0
        ) as http_client:

            async with streamable_http_client(
                MCP_URL,
                http_client=http_client
            ) as (read, write):

                async with ClientSession(read, write) as session:
                    await session.initialize()

                    result = await session.call_tool(
                        name,
                        arguments=arguments or {}
                    )

                    return result.model_dump(mode="json")


async def test_client():

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{BASE_URL}/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanut"],
                "city": "Bengaluru",
                "budget": 500
            }
        )

        response.raise_for_status()
        token = response.json()["token"]

    mcp_client = TwiggyMCPClient(token)

    tools = await mcp_client.list_tools()

    print("\nMCP connection successful!")
    print("Available tools:")

    for tool in tools:
        print("-", tool["name"])

    result = await mcp_client.call_tool("view_cart")

    print("\nCart response:")
    print(result)


if __name__ == "__main__":
    asyncio.run(test_client())
