from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.agent import AgroAgent
from app.config import get_settings
from app.llm import build_llm
from app.retriever import build_retriever
from app.telemetry import Telemetry
from app.tools import PriceTools

app = FastAPI(
    title="Agro AI Assistant",
    description="Tarım emtia ekipleri için RAG + function calling tabanlı kurumsal AI asistanı",
    version="1.0.0",
)


class Message(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[Message] = []


class Source(BaseModel):
    n: int
    source: str
    title: str
    excerpt: str


class ChatResponse(BaseModel):
    request_id: int | None
    answer: str
    sources: list[Source]
    tools_used: list[str]
    flags: list[str]
    blocked: bool
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: int


class FeedbackRequest(BaseModel):
    request_id: int
    score: int = Field(ge=-1, le=1)


@lru_cache
def get_telemetry() -> Telemetry:
    return Telemetry(get_settings())


@lru_cache
def get_agent() -> AgroAgent:
    settings = get_settings()
    llm = build_llm(settings)
    return AgroAgent(
        llm=llm,
        retriever=build_retriever(llm, settings),
        tools=PriceTools(settings.prices_db_path),
        telemetry=get_telemetry(),
        settings=settings,
    )


@app.get("/health")
def health():
    return {"status": "ok", "provider": get_settings().llm_provider}


@app.post("/chat", response_model=ChatResponse, operation_id="askAgroAssistant",
          summary="Tarım ürünleri, prosedürler ve hal fiyatları hakkında soru sor")
def chat(request: ChatRequest, agent: AgroAgent = Depends(get_agent)):
    history = [m.model_dump() for m in request.history]
    return asdict(agent.ask(request.question, history))


@app.post("/feedback", operation_id="sendFeedback")
def feedback(request: FeedbackRequest, telemetry: Telemetry = Depends(get_telemetry)):
    if not telemetry.feedback(request.request_id, request.score):
        raise HTTPException(status_code=404, detail="request_id bulunamadı")
    return {"ok": True}


@app.get("/metrics", operation_id="getMetrics")
def metrics(telemetry: Telemetry = Depends(get_telemetry)):
    return telemetry.summary()


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index():
    return (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")
