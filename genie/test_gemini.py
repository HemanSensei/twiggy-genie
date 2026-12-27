
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

model = os.getenv("GEMINI_MODEL")

def get_price(dish: str) -> str:
    """Return the price of a dish."""
    return "150 rupees"

response = client.models.generate_content(
    model=model,
    contents="Use the get_price tool to find the price of dosa.",
    config=types.GenerateContentConfig(
        tools=[get_price]
    )
)

print(response.text)
