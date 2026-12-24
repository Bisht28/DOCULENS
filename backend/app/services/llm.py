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


_LANGUAGE_NAMES = {"en": "English", "de": "German", "fr": "French", "es": "Spanish"}

TRANSLATE_PROMPT = (
    "Translate the user's search query into {language}. Keep names, numbers "
    "and codes unchanged. Reply with the translation only, nothing else."
)


def _format_history(history: list[tuple[str, str]]) -> str:
    return "\n".join(f"{role.capitalize()}: {text}" for role, text in history)


def build_prompt(
    question: str,
    passages: list[tuple[str, str]],
    history: list[tuple[str, str]] = (),
    answer_language: str | None = None,
) -> str:
    """`passages` is a list of (source filename, text); `history` of (role, text)."""
    context = "\n\n".join(
        f"--- From {name} ---\n{text}" for name, text in passages
    )
    conversation = (
        f"Conversation so far:\n{_format_history(history)}\n\n" if history else ""
    )
    # Small models drift into the documents' language when it differs from
    # the question's, so name the answer language outright.
    language = _LANGUAGE_NAMES.get(answer_language or "")
    instruction = f"\n\nAnswer in {language}." if language else ""
    return (
        f"{context}\n\n--- End of documents ---\n\n"
        f"{conversation}Question: {question}{instruction}"
    )


async def standalone_question(question: str, history: list[tuple[str, str]]) -> str:
    """Resolve a follow-up question against the conversation so it can be searched for."""
    if not history:
        return question
    # Follow-ups almost always refer to the latest exchange; giving a small
    # model the whole conversation makes it rewrite an older question instead.
    recent = list(history)[-2:]
    try:
        rewritten = await generate(
            f"Conversation:\n{_format_history(recent)}\n\n"
            f"Question to rewrite: {question}",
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


def groq_models() -> list[str]:
    """GROQ_MODEL may list several models, comma-separated, tried in order."""
    return [m.strip() for m in settings.GROQ_MODEL.split(",") if m.strip()]


def _groq_body(prompt: str, system: str, model: str) -> dict:
    body = {
        "model": model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    }
    # Reasoning models think before answering: keep that short (gpt-oss)
    # or out of the reply (qwen).
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    elif "qwen" in model:
        body["reasoning_format"] = "hidden"
    return body


async def _groq(prompt: str, system: str) -> str:
    """Groq's OpenAI-compatible chat API.

    The free tier limits each model separately (100 requests a day), so when
    one model is rate-limited the next one in GROQ_MODEL is tried.
    """
    if not settings.GROQ_API_KEY:
        raise LLMError("LLM_PROVIDER is 'groq' but GROQ_API_KEY is not set.")
    for model in groq_models():
        try:
            async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
                response = await client.post(
                    f"{settings.GROQ_BASE_URL}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                    json=_groq_body(prompt, system, model),
                )
        except httpx.HTTPError as exc:
            raise LLMError("Could not reach the Groq API.") from exc

        if response.status_code == 429:
            continue
        if response.status_code != 200:
            raise LLMError(
                f"Groq returned {response.status_code} for model "
                f"'{model}': {response.text[:200]}"
            )
        return response.json()["choices"][0]["message"]["content"].strip()

    raise LLMError("The free answer quota is used up for now. Please try again later.")


_PROVIDERS = {"ollama": _ollama, "groq": _groq}


def model_name() -> str:
    model = groq_models()[0] if settings.LLM_PROVIDER == "groq" else settings.OLLAMA_MODEL
    return f"{settings.LLM_PROVIDER}/{model}"


async def generate(prompt: str, system: str = SYSTEM_PROMPT) -> str:
    provider = _PROVIDERS.get(settings.LLM_PROVIDER)
    if provider is None:
        raise LLMError(f"Unknown LLM_PROVIDER '{settings.LLM_PROVIDER}'")
    return await provider(prompt, system)


async def translate_query(question: str, language_code: str) -> str | None:
    """The question in another language, so keyword search can match documents
    written in it ("master thesis" -> "Masterarbeit"). None if it cannot be done."""
    language = _LANGUAGE_NAMES.get(language_code)
    if not language:
        return None
    try:
        translated = await generate(
            question, system=TRANSLATE_PROMPT.format(language=language)
        )
    except LLMError:
        return None
    translated = translated.strip().strip('"')
    if not translated or len(translated) > 3 * len(question) + 200:
        return None
    return translated
