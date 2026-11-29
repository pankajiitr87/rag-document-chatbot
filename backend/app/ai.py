"""All Gemini calls live here, so the provider can be swapped in one place."""
import math
import time

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

BATCH_SIZE = 50
RETRY_CODES = {429, 500, 502, 503, 504}


class AIError(RuntimeError):
    pass


class LLMAnswer(BaseModel):
    found: bool
    answer: str
    cited_sources: list[int]


def normalize(vector: list[float]) -> list[float]:
    length = math.sqrt(sum(v * v for v in vector))
    return [v / length for v in vector] if length else vector


def with_retry(call, attempts: int = 4):
    for attempt in range(attempts):
        try:
            return call()
        except errors.APIError as exc:
            if exc.code not in RETRY_CODES or attempt == attempts - 1:
                raise AIError(f"Gemini API error {exc.code}") from exc
            time.sleep(2 ** attempt)
        except Exception as exc:  # network errors, timeouts
            if attempt == attempts - 1:
                raise AIError("Could not reach the Gemini API") from exc
            time.sleep(2 ** attempt)


class GeminiClient:
    def __init__(self, api_key: str, chat_model: str, embed_model: str, dim: int):
        # SDK 3.x defaults to the v1 endpoint. v1beta is set explicitly because it is the
        # long-standing endpoint for system instructions and JSON schema output.
        self.client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(api_version="v1beta")
        )
        self.chat_model = chat_model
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
                )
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
        response = with_retry(
            lambda: self.client.models.generate_content(
                model=self.chat_model, contents=prompt, config=config
            )
        )
        try:
            return LLMAnswer.model_validate_json(response.text or "")
        except ValueError as exc:
            raise AIError("The model returned an invalid response") from exc
