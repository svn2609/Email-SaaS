import os
import httpx
import logging
from typing import List

logger = logging.getLogger(__name__)

# from dotenv import load_dotenv
# load_dotenv(dotenv_path=".env")


OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_EMBEDDING_MODEL = "text-embedding-ada-002"  # or text-embedding-3-small later

print("OPENAI_API_KEY:", OPENAI_API_KEY)
print("OPENAI_EMBEDDING_MODEL:", OPENAI_EMBEDDING_MODEL)

async def get_embeddings(text: str) -> List[float]:
    """
    Python equivalent of getEmbeddings(text) from embeddings.ts
    """
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY is not set")

    # Match JS behavior: replace newlines
    cleaned = text.replace("\n", " ")

    url = "https://api.openai.com/v1/embeddings"
    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": OPENAI_EMBEDDING_MODEL,
        "input": cleaned,
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(url, headers=headers, json=payload, timeout=60.0)
        data = resp.json()

    if "error" in data:
        logger.error("OpenAI embeddings error: %s", data["error"])
        raise RuntimeError(data["error"].get("message", "Unknown OpenAI error"))

    # print("Embedding Data:", data)
    return data["data"][0]["embedding"]

# import asyncio
# async def test():
#     emb = await get_embeddings("hello world !!")
#     print("Got embedding of length:", len(emb))

# if __name__ == "__main__":
#     asyncio.run(test())

