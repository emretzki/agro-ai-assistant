import json
import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from app.chunking import Chunk
from app.config import Settings


@dataclass
class SearchHit:
    id: str
    source: str
    title: str
    content: str
    score: float


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank + 1)
    return scores


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def tokenize(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


class LocalRetriever:
    def __init__(self, llm, index_path: str = "data/local_index.json"):
        self.llm = llm
        self.index_path = Path(index_path)
        self.items: list[dict] = []
        if self.index_path.exists():
            self.items = json.loads(self.index_path.read_text(encoding="utf-8"))

    def index(self, chunks: list[Chunk]) -> int:
        vectors = self.llm.embed([c.content for c in chunks])
        self.items = [{**asdict(c), "vector": v} for c, v in zip(chunks, vectors)]
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")
        return len(self.items)

    def search(self, query: str, top_k: int) -> list[SearchHit]:
        if not self.items:
            return []
        query_vector = self.llm.embed([query])[0]
        query_terms = set(tokenize(query))
        by_vector = sorted(self.items, key=lambda i: cosine(query_vector, i["vector"]), reverse=True)
        by_keyword = sorted(self.items, key=lambda i: len(query_terms & set(tokenize(i["content"]))), reverse=True)
        fused = reciprocal_rank_fusion([[i["id"] for i in by_vector], [i["id"] for i in by_keyword]])
        lookup = {i["id"]: i for i in self.items}
        best = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
        return [
            SearchHit(id=doc_id, source=lookup[doc_id]["source"], title=lookup[doc_id]["title"],
                      content=lookup[doc_id]["content"], score=score)
            for doc_id, score in best
        ]


class AzureSearchRetriever:
    def __init__(self, llm, settings: Settings):
        from azure.core.credentials import AzureKeyCredential
        from azure.search.documents import SearchClient
        from azure.search.documents.indexes import SearchIndexClient

        self.llm = llm
        self.settings = settings
        credential = AzureKeyCredential(settings.azure_search_api_key)
        self.index_client = SearchIndexClient(settings.azure_search_endpoint, credential)
        self.search_client = SearchClient(settings.azure_search_endpoint, settings.azure_search_index, credential)

    def create_index(self) -> None:
        from azure.search.documents.indexes.models import (
            HnswAlgorithmConfiguration,
            SearchableField,
            SearchField,
            SearchFieldDataType,
            SearchIndex,
            SimpleField,
            VectorSearch,
            VectorSearchProfile,
        )

        fields = [
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SimpleField(name="source", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="title", type=SearchFieldDataType.String),
            SearchableField(name="content", type=SearchFieldDataType.String, analyzer_name="tr.microsoft"),
            SearchField(
                name="content_vector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=self.settings.embedding_dimensions,
                vector_search_profile_name="hnsw-profile",
            ),
        ]
        vector_search = VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
            profiles=[VectorSearchProfile(name="hnsw-profile", algorithm_configuration_name="hnsw")],
        )
        index = SearchIndex(name=self.settings.azure_search_index, fields=fields, vector_search=vector_search)
        self.index_client.create_or_update_index(index)

    def index(self, chunks: list[Chunk]) -> int:
        self.create_index()
        vectors = self.llm.embed([c.content for c in chunks])
        documents = [{**asdict(c), "content_vector": v} for c, v in zip(chunks, vectors)]
        self.search_client.upload_documents(documents=documents)
        return len(documents)

    def search(self, query: str, top_k: int) -> list[SearchHit]:
        from azure.search.documents.models import VectorizedQuery

        vector = self.llm.embed([query])[0]
        results = self.search_client.search(
            search_text=query,
            vector_queries=[VectorizedQuery(vector=vector, k_nearest_neighbors=top_k * 2, fields="content_vector")],
            select=["id", "source", "title", "content"],
            top=top_k,
        )
        return [
            SearchHit(id=r["id"], source=r["source"], title=r["title"], content=r["content"], score=r["@search.score"])
            for r in results
        ]


def build_retriever(llm, settings: Settings):
    if settings.azure_search_endpoint and settings.llm_provider != "mock":
        return AzureSearchRetriever(llm, settings)
    return LocalRetriever(llm)
