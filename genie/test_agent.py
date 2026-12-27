
import asyncio
import httpx

from genie.agent import TwiggyAgent
from genie.mcp_client import BASE_URL


async def main():

    profile = {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "budget": 500
    }

    async with httpx.AsyncClient() as client:

        response = await client.post(
            f"{BASE_URL}/api/eval/token",
            json=profile
        )

        response.raise_for_status()
        token = response.json()["token"]

    agent = TwiggyAgent(token, profile)

    print("\n============================")
    print("     TWIGGY GENIE AI")
    print("============================")
    print("Type 'exit' to quit.\n")

    while True:

        message = input("You: ").strip()

        if message.lower() == "exit":
            break

        if not message:
            continue

        try:
            reply = await agent.chat(message)

            print("\nGenie:", reply)

            print("\nTool trace:", agent.tool_trace)
            print()

        except Exception as error:
            print("\nError:", repr(error))


if __name__ == "__main__":
    asyncio.run(main())
