"""All Gemini calls live here, so the provider can be swapped in one place."""
import logging
import math
import threading
import time

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

log = logging.getLogger("ai")

BATCH_SIZE = 50
RETRY_CODES = {429, 500, 502, 503, 504}
ATTEMPTS_PER_CHAT_MODEL = 2  # then move on to the next fallback model


class AIError(RuntimeError):
    pass


class LLMAnswer(BaseModel):
    found: bool
    answer: str
    cited_sources: list[int]


def normalize(vector: list[float]) -> list[float]:
    length = math.sqrt(sum(v * v for v in vector))
    return [v / length for v in vector] if length else vector


def with_deadline(call, seconds: float | None):
    """Run call() but give up after `seconds`.

    The SDK's own timeout does not stop every stuck connection (seen in production), so the
    call runs in a daemon thread. A thread that never returns is abandoned, not waited for.
    """
    if seconds is None:
        return call()
    result: dict = {}

    def target():
        try:
            result["value"] = call()
        except BaseException as exc:  # handed back to the caller below
            result["error"] = exc

    worker = threading.Thread(target=target, daemon=True, name="gemini-call")
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        raise TimeoutError(f"Gemini call did not finish in {seconds}s")
    if "error" in result:
        raise result["error"]
    return result["value"]


def with_retry(call, attempts: int = 4, timeout: float | None = None):
    for attempt in range(attempts):
        try:
            return with_deadline(call, timeout)
        except errors.APIError as exc:
            if exc.code not in RETRY_CODES or attempt == attempts - 1:
                raise AIError(f"Gemini API error {exc.code}") from exc
            time.sleep(2 ** attempt)
        except Exception as exc:  # network errors, timeouts
            if attempt == attempts - 1:
                raise AIError("Could not reach the Gemini API") from exc
            time.sleep(2 ** attempt)


class GeminiClient:
    timeout_s: float = 20  # per chat attempt; embeddings get 3x (batches are larger)

    def __init__(
        self,
        api_key: str,
        chat_model: str,
        embed_model: str,
        dim: int,
        fallback_models: list[str] | None = None,
        timeout_s: float = 20,
    ):
        # SDK 3.x defaults to the v1 endpoint. v1beta is set explicitly because it is the
        # long-standing endpoint for system instructions and JSON schema output.
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(api_version="v1beta", timeout=int(timeout_s * 3000)),
        )
        self.timeout_s = timeout_s
        self.chat_model = chat_model
        # Busy models return 503/504 at peak times; the next model in the list is tried.
        self.chat_models = [chat_model] + [m for m in (fallback_models or []) if m != chat_model]
        self.embed_model = embed_model
        self.dim = dim

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        config = types.EmbedContentConfig(task_type=task_type, output_dimensionality=self.dim)
        vectors: list[list[float]] = []
        for i in range(0, len(texts), BATCH_SIZE):
            batch = texts[i : i + BATCH_SIZE]
            response = with_retry(
                lambda: self.client.models.embed_content(
                    model=self.embed_model, contents=batch, config=config
                ),
                timeout=self.timeout_s * 3,
            )
            vectors.extend(normalize(e.values) for e in response.embeddings)
        if len(vectors) != len(texts):
            raise AIError("Embedding count does not match input count")
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]

    def generate(self, system: str, prompt: str) -> LLMAnswer:
        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=LLMAnswer,
        )
        last_error: AIError | None = None
        for model in self.chat_models:
            try:
                response = with_retry(
                    lambda: self.client.models.generate_content(
                        model=model, contents=prompt, config=config
                    ),
                    attempts=ATTEMPTS_PER_CHAT_MODEL,
                    timeout=self.timeout_s,
                )
                return LLMAnswer.model_validate_json(response.text or "")
            except AIError as exc:
                log.warning("chat model %s failed (%s); trying the next model", model, exc)
                last_error = exc
            except ValueError as exc:
                log.warning("chat model %s returned invalid JSON; trying the next model", model)
                last_error = AIError("The model returned an invalid response")
                last_error.__cause__ = exc
        raise last_error or AIError("No chat model configured")
