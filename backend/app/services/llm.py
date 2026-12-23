"""Answer generation. One entry point, `generate`, so the provider can be swapped in config."""

import httpx

from app.config import settings


class LLMError(Exception):
    """The language model could not be reached or returned an error."""


SYSTEM_PROMPT = (
    "You are a helpful assistant answering questions about the user's documents. "
    "Use only the document text provided. "
    "Answer directly and completely, in plain sentences or a short list. "
    "Do not mention 'excerpts', 'context' or numbering, and do not open with "
    "phrases like 'According to the documents'; just give the answer. "
    "If the question is broad (for example 'what is this?'), summarise what the "
    "documents contain. "
    "Copy numbers, units and names exactly as written; never convert or relabel units. "
    "If the text does not contain the answer, say so briefly. "
    "Always answer in the language of the latest question, even if earlier "
    "turns or the documents are in another language."
)


REWRITE_PROMPT = (
    "You prepare search queries. Given a conversation and the user's last "
    "question, output that question as a standalone search query.\n"
    "- If the question depends on the conversation (words like 'it', 'that', "
    "'this', 'he', 'they'), replace those words with what they refer to.\n"
    "- If the question is already complete or starts a new topic, output it "
    "unchanged. Never add the earlier topic to an unrelated question.\n"
    "Keep the question's language. Output the query only, nothing else."
)


def _format_history(history: list[tuple[str, str]]) -> str:
    return "\n".join(f"{role.capitalize()}: {text}" for role, text in history)


def build_prompt(
    question: str,
    passages: list[tuple[str, str]],
    history: list[tuple[str, str]] = (),
) -> str:
    """`passages` is a list of (source filename, text); `history` of (role, text)."""
    context = "\n\n".join(
        f"--- From {name} ---\n{text}" for name, text in passages
    )
    conversation = (
        f"Conversation so far:\n{_format_history(history)}\n\n" if history else ""
    )
    return (
        f"{context}\n\n--- End of documents ---\n\n"
        f"{conversation}Question: {question}"
    )


async def standalone_question(question: str, history: list[tuple[str, str]]) -> str:
    """Resolve a follow-up question against the conversation so it can be searched for."""
    if not history:
        return question
    try:
        rewritten = await generate(
            f"{_format_history(history)}\nUser: {question}",
            system=REWRITE_PROMPT,
        )
    except LLMError:
        return question
    rewritten = rewritten.strip().strip('"')
    # A long reply means the model answered instead of rewriting; ignore it.
    if not rewritten or len(rewritten) > 3 * len(question) + 200:
        return question
    return rewritten


async def _ollama(prompt: str, system: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
            response = await client.post(
                f"{settings.OLLAMA_BASE_URL}/api/chat",
                json={
                    "model": settings.OLLAMA_MODEL,
                    "stream": False,
                    "options": {
                        "temperature": 0.1,
                        "num_ctx": settings.OLLAMA_NUM_CTX,
                    },
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                },
            )
    except httpx.HTTPError as exc:
        raise LLMError(
            f"Could not reach Ollama at {settings.OLLAMA_BASE_URL}. "
            "Is `ollama serve` running?"
        ) from exc

    if response.status_code != 200:
        raise LLMError(
            f"Ollama returned {response.status_code} for model "
            f"'{settings.OLLAMA_MODEL}': {response.text[:200]}"
        )
    return response.json()["message"]["content"].strip()


_PROVIDERS = {"ollama": _ollama}


def model_name() -> str:
    return f"{settings.LLM_PROVIDER}/{settings.OLLAMA_MODEL}"


async def generate(prompt: str, system: str = SYSTEM_PROMPT) -> str:
    provider = _PROVIDERS.get(settings.LLM_PROVIDER)
    if provider is None:
        raise LLMError(f"Unknown LLM_PROVIDER '{settings.LLM_PROVIDER}'")
    return await provider(prompt, system)
