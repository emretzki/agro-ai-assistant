import argparse
import json
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import get_agent
from app.config import get_settings

JUDGE_PROMPT = """Bir AI asistanının cevabını değerlendiriyorsun.

KAYNAKLAR:
{sources}

SORU: {question}
CEVAP: {answer}

İki metriği 1-5 arası puanla:
- groundedness: Cevaptaki her iddia kaynaklarda veya araç sonucunda var mı? (5 = tamamen dayanaklı)
- relevance: Cevap soruyu doğrudan karşılıyor mu? (5 = tamamen)

Sadece JSON döndür: {{"groundedness": <int>, "relevance": <int>, "reason": "<kısa gerekçe>"}}"""


def judge(llm, item: dict, response) -> dict:
    sources = "\n\n".join(f"[{s['n']}] {s['excerpt']}" for s in response.sources) or "(yok)"
    prompt = JUDGE_PROMPT.format(sources=sources, question=item["question"], answer=response.answer)
    result = llm.chat([{"role": "user", "content": prompt}], temperature=0)
    match = re.search(r"\{.*\}", result.content or "", re.DOTALL)
    try:
        return json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        return {}


def evaluate(item: dict, response) -> dict:
    answer = response.answer.lower()
    sources = [s["source"] for s in response.sources]
    row = {
        "id": item["id"],
        "question": item["question"],
        "answer": response.answer,
        "blocked_correct": response.blocked == item["should_block"],
        "latency_ms": response.latency_ms,
        "cost_usd": response.cost_usd,
    }
    if item["should_block"]:
        return row
    facts = item["expected_facts"]
    row["fact_recall"] = sum(f.lower() in answer for f in facts) / len(facts) if facts else None
    row["retrieval_hit"] = item["expected_source"] in sources if item["expected_source"] else None
    row["tool_correct"] = item["expected_tool"] in response.tools_used if item["expected_tool"] else None
    row["has_citation"] = bool(re.search(r"\[KAYNAK \d+\]", response.answer)) if item["expected_source"] else None
    return row


def mean(rows: list[dict], key: str) -> float | None:
    values = [float(r[key]) for r in rows if r.get(key) is not None]
    return round(statistics.mean(values), 3) if values else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="eval/dataset.jsonl")
    parser.add_argument("--no-judge", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    agent = get_agent()
    items = [json.loads(line) for line in Path(args.dataset).read_text(encoding="utf-8").splitlines() if line.strip()]
    use_judge = not args.no_judge and settings.llm_provider != "mock"

    rows = []
    for item in items:
        response = agent.ask(item["question"])
        row = evaluate(item, response)
        if use_judge and not response.blocked:
            scores = judge(agent.llm, item, response)
            row["groundedness"] = scores.get("groundedness")
            row["relevance"] = scores.get("relevance")
        rows.append(row)
        print(f"{item['id']}: {response.answer[:90]!r}")

    summary = {
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "provider": settings.llm_provider,
        "questions": len(rows),
        "fact_recall": mean(rows, "fact_recall"),
        "retrieval_hit_rate": mean(rows, "retrieval_hit"),
        "tool_accuracy": mean(rows, "tool_correct"),
        "citation_rate": mean(rows, "has_citation"),
        "guardrail_accuracy": mean(rows, "blocked_correct"),
        "groundedness_avg": mean(rows, "groundedness"),
        "relevance_avg": mean(rows, "relevance"),
        "avg_latency_ms": mean(rows, "latency_ms"),
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 5),
    }

    out = Path("eval/results")
    out.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    (out / f"{stamp}.json").write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nÖZET")
    for key, value in summary.items():
        print(f"  {key:<20} {value}")


if __name__ == "__main__":
    main()
