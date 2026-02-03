# app/routes/users.py
import os
import json
import httpx
import logging
from datetime import datetime
from pydantic import BaseModel
from typing import AsyncGenerator, Any, Dict, Optional, List, Literal
from fastapi.responses import StreamingResponse
from fastapi import APIRouter, Depends, HTTPException, status, Body

from app.core.config import settings

import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["users"])

OPENAI_API_KEY = settings.OPENAI_API_KEY
OPENAI_MODEL = settings.OPENAI_MODEL
OPENAI_URL = settings.OPENAI_URL
ORAMA_SERVICE_URL = settings.ORAMA_SERVICE_URL

if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY is not set")


class GenerateEmailRequest(BaseModel):
    context: str
    prompt: str

class AutocompleteRequest(BaseModel):
    context: str
    prompt: str

# ---------- Routes ----------
@router.post(
    "/mail/generateEmail",
    status_code=status.HTTP_201_CREATED,
    summary="Generate Email",
)
async def generate_email_stream(req: 'GenerateEmailRequest'):
    """
    Streaming version of generateEmail(context, prompt).
    Returns a text/plain stream of the email body.
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    system_prompt = (
        "You are an AI email assistant embedded in an email client app. "
        "Your purpose is to help the user compose emails by providing suggestions "
        "and relevant information based on the context of their previous emails."
    )

    user_prompt = f"""
THE TIME NOW IS {now_str}

START CONTEXT BLOCK
{req.context}
END OF CONTEXT BLOCK

USER PROMPT:
{req.prompt}

When responding, please keep in mind:
- Be helpful, clever, and articulate. 
- Rely on the provided email context to inform your response.
- If the context does not contain enough information to fully address the prompt, politely give a draft response.
- Avoid apologizing for previous responses. Instead, indicate that you have updated your knowledge based on new information.
- Do not invent or speculate about anything that is not directly supported by the email context.
- Keep your response focused and relevant to the user's prompt.
- Don't add fluff like 'Heres your email' or 'Here's your email' or anything like that.
- Directly output the email, no need to say 'Here is your email' or anything like that.
- No need to output subject.
""".strip()

    async def token_generator():
        async for chunk in openai_stream(system_prompt, user_prompt):
            yield chunk

    return StreamingResponse(token_generator(), media_type="text/plain")


# --------- Route: /autocomplete (streaming) --------- #
@router.post(
    "/mail/autocomplete",
    status_code=status.HTTP_201_CREATED,
    summary="Autocomplete",
)
async def autocomplete_stream(req: AutocompleteRequest):
    """
    Streaming version of generate(context, prompt).
    `req.prompt` is the partial text to be autocompleted.
    """
    system_prompt = (
        "ALWAYS RESPOND IN PLAIN TEXT, no html or markdown.\n"
        "You are a helpful AI embedded in an email client app that is used to autocomplete sentences, "
        "similar to Google Gmail autocomplete.\n"
        "The traits of AI include expert knowledge, helpfulness, cleverness, and articulateness.\n"
        "AI is a well-behaved and well-mannered individual.\n"
        "AI is always friendly, kind, and inspiring, and is eager to provide vivid and thoughtful responses.\n"
    )

    user_prompt = f"""
I am writing a piece of text in an email client.

Help me complete my train of thought here: <input>{req.prompt}</input>

Keep the tone of the text consistent with the rest of the text.
Keep the response short and sweet. Act like a copilot: finish my sentence if need be,
but don't try to generate a whole new paragraph.
Do not add fluff like "I'm here to help you" or "I'm a helpful AI" or anything like that.

Your output is directly concatenated to the input, so do not add any new lines or formatting, just plain text.
""".strip()

    async def token_generator():
        async for chunk in openai_stream(system_prompt, user_prompt):
            yield chunk

    return StreamingResponse(token_generator(), media_type="text/plain")

async def openai_stream(
    system_prompt: str,
    user_prompt: str,
) -> AsyncGenerator[str, None]:
    """
    Call OpenAI chat completions with stream=True and yield content tokens.
    """
    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    payload: Dict[str, Any] = {
        "model": OPENAI_MODEL,
        "stream": True,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.7,
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        async with client.stream("POST", OPENAI_URL, headers=headers, json=payload) as resp:
            try:
                resp.raise_for_status()
            except httpx.HTTPStatusError as exc:
                text = await resp.aread()
                logger.error(
                    "OpenAI stream error: %s - %s",
                    exc.response.status_code,
                    text.decode("utf-8", errors="ignore"),
                )
                raise HTTPException(status_code=500, detail="Error calling OpenAI API")

            async for line in resp.aiter_lines():
                if not line:
                    continue
                if not line.startswith("data:"):
                    continue

                data_str = line[len("data:"):].strip()
                if data_str == "[DONE]":
                    break

                try:
                    data = json.loads(data_str)
                    delta = data["choices"][0]["delta"]
                    content = delta.get("content")
                    if content:
                        yield content
                except Exception as e:
                    logger.error("Error parsing OpenAI stream chunk: %s | line=%s", e, line)


RoleLiteral = Literal["system", "user", "assistant"]

class ChatMessage(BaseModel):
    role: RoleLiteral
    content: Any  # we'll cast to str when sending to OpenAI

class ChatWithContextRequest(BaseModel):
    messages: List[ChatMessage]
    accountId: str

async def orama_vector_search(account_id: str, term: str) -> Dict[str, Any]:
    """
    Call your Orama microservice: POST /vector-search
    body: { "term": "..." }
    """
    url = f"{ORAMA_SERVICE_URL.rstrip('/')}/vector-search"
    print("ORAMA SERVICE URL:", url)
    payload = {"accountId": account_id, "term": term}

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=payload)
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Orama vectorSearch error: %s - %s",
                exc.response.status_code,
                resp.text,
            )
            raise HTTPException(status_code=500, detail="Error calling Orama service")
    return resp.json()


# ---------- Helper: OpenAI streaming with messages[] ----------

async def openai_stream_messages(
    messages: List[Dict[str, str]],
) -> AsyncGenerator[str, None]:
    """
    Stream tokens from OpenAI given a full `messages` list
    (system + user messages).
    """
    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    payload: Dict[str, Any] = {
        "model": OPENAI_MODEL,
        "stream": True,
        "messages": messages,
        "temperature": 0.7,
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        async with client.stream("POST", OPENAI_URL, headers=headers, json=payload) as resp:
            try:
                resp.raise_for_status()
            except httpx.HTTPStatusError as exc:
                text = await resp.aread()
                logger.error(
                    "OpenAI stream error: %s - %s",
                    exc.response.status_code,
                    text.decode("utf-8", errors="ignore"),
                )
                raise HTTPException(status_code=500, detail="Error calling OpenAI API")

            async for line in resp.aiter_lines():
                if not line:
                    continue
                if not line.startswith("data:"):
                    continue

                data_str = line[len("data:"):].strip()
                if data_str == "[DONE]":
                    break

                try:
                    data = json.loads(data_str)
                    delta = data["choices"][0]["delta"]
                    content = delta.get("content")
                    if content:
                        yield content
                except Exception as e:
                    logger.error("Error parsing OpenAI stream chunk: %s | line=%s", e, line)


# ---------- Route: chat with RAG context (TS POST handler port) ----------

@router.post("/chat/context")
async def chat_with_context(req: ChatWithContextRequest):
    """
    Python + FastAPI streaming equivalent of your Next.js POST route:
    - Uses Orama vectorSearch with last message
    - Builds system message with context hits
    - Streams OpenAI response
    """

    if not req.messages:
        raise HTTPException(status_code=400, detail="No messages provided")

    # 1) Last message → term for Orama
    last_message = req.messages[-1]
    term = str(last_message.content)

    # 2) Call Orama for context
    context = await orama_vector_search(req.accountId, term)
    hits = context.get("hits", [])

    logger.info("Orama vectorSearch returned %d hits", len(hits))

    # 3) Build the system message with context block
    context_block = "\n".join(
        json.dumps(hit.get("document", {})) for hit in hits
    )

    system_content = f"""You are an AI email assistant embedded in an email client app. Your purpose is to help the user compose emails by answering questions, providing suggestions, and offering relevant information based on the context of their previous emails.
      
START CONTEXT BLOCK
{context_block}
END OF CONTEXT BLOCK

When responding, please keep in mind:
- Be helpful, clever, and articulate.
- Rely on the provided email context to inform your responses.
- If the context does not contain enough information to answer a question, politely say you don't have enough information.
- Avoid apologizing for previous responses. Instead, indicate that you have updated your knowledge based on new information.
- Do not invent or speculate about anything that is not directly supported by the email context.
- Keep your responses concise and relevant to the user's questions or the email being composed.
""".strip()

    system_message = {
        "role": "system",
        "content": system_content,
    }

    # 4) Only keep user messages (like your TS filter)
    user_messages = [
        {
            "role": m.role,
            "content": str(m.content),
        }
        for m in req.messages
        if m.role == "user"
    ]

    openai_messages = [system_message, *user_messages]

    async def token_generator():
        async for chunk in openai_stream_messages(openai_messages):
            # yield chunk
            yield f"0:{json.dumps(chunk)}\n"

    return StreamingResponse(token_generator(), media_type="text/plain")
