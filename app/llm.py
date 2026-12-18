import hashlib
import math
from dataclasses import dataclass, field
from typing import Any

from app.config import Settings


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass
class ChatResult:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0


class AzureLLM:
    def __init__(self, settings: Settings):
        from openai import AzureOpenAI

        self.settings = settings
        self.client = AzureOpenAI(
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key,
            api_version=settings.azure_openai_api_version,
        )

    def chat(self, messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.1) -> ChatResult:
        kwargs: dict[str, Any] = {
            "model": self.settings.azure_openai_chat_deployment,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        response = self.client.chat.completions.create(**kwargs)
        message = response.choices[0].message
        calls = [
            ToolCall(id=c.id, name=c.function.name, arguments=c.function.arguments)
            for c in (message.tool_calls or [])
        ]
        usage = response.usage
        return ChatResult(
            content=message.content,
            tool_calls=calls,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        response = self.client.embeddings.create(
            model=self.settings.azure_openai_embedding_deployment,
            input=texts,
        )
        return [item.embedding for item in response.data]


class MockLLM:
    def __init__(self, settings: Settings | None = None, dimensions: int = 64):
        self.dimensions = dimensions

    def chat(self, messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.1) -> ChatResult:
        context = next((m["content"] for m in messages if m["content"] and m["content"].startswith("KAYNAKLAR:")), "")
        blocks = context.split("[KAYNAK 1]", 1)
        first_source = blocks[1].split("\n", 1)[1] if len(blocks) > 1 else ""
        answer = f"(mock) {first_source[:200].strip()} [KAYNAK 1]" if first_source else "(mock) Bu bilgi elimdeki kaynaklarda yok."
        return ChatResult(content=answer, prompt_tokens=100, completion_tokens=30)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._hash_embed(t) for t in texts]

    def _hash_embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for token in text.lower().split():
            digest = int(hashlib.md5(token.encode()).hexdigest(), 16)
            vector[digest % self.dimensions] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]


def build_llm(settings: Settings):
    if settings.llm_provider == "mock":
        return MockLLM(settings)
    return AzureLLM(settings)
