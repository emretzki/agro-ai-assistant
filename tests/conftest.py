from pathlib import Path

import pytest

from app.agent import AgroAgent
from app.chunking import chunk_folder
from app.config import Settings
from app.llm import ChatResult, MockLLM, ToolCall
from app.retriever import LocalRetriever
from app.telemetry import Telemetry
from app.tools import PriceTools
from scripts.seed_prices import seed

ROOT = Path(__file__).resolve().parents[1]


class ScriptedLLM(MockLLM):
    def __init__(self, script: list[ChatResult]):
        super().__init__()
        self.script = list(script)
        self.calls: list[list[dict]] = []

    def chat(self, messages, tools=None, temperature=0.1):
        self.calls.append(messages)
        return self.script.pop(0) if self.script else ChatResult(content="bitti [KAYNAK 1]")


@pytest.fixture
def settings(tmp_path) -> Settings:
    s = Settings(
        llm_provider="mock",
        prices_db_path=str(tmp_path / "prices.db"),
        telemetry_db_path=str(tmp_path / "telemetry.db"),
        azure_content_safety_endpoint="",
    )
    seed(s.prices_db_path, days=30)
    return s


@pytest.fixture
def retriever(tmp_path):
    r = LocalRetriever(MockLLM(), index_path=str(tmp_path / "index.json"))
    r.index(chunk_folder(ROOT / "data" / "docs", 800, 120))
    return r


@pytest.fixture
def make_agent(settings, retriever):
    def factory(llm):
        retriever.llm = llm
        return AgroAgent(llm, retriever, PriceTools(settings.prices_db_path), Telemetry(settings), settings)

    return factory


@pytest.fixture
def tool_call():
    def factory(name, arguments, call_id="call_1"):
        return ChatResult(content=None, tool_calls=[ToolCall(id=call_id, name=name, arguments=arguments)],
                          prompt_tokens=50, completion_tokens=10)

    return factory
