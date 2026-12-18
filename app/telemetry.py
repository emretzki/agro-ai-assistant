import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from app.config import Settings


class Telemetry:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.db_path = settings.telemetry_db_path
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT,
                    question TEXT,
                    blocked INTEGER,
                    flags TEXT,
                    tools_used TEXT,
                    source_count INTEGER,
                    prompt_tokens INTEGER,
                    completion_tokens INTEGER,
                    cost_usd REAL,
                    latency_ms INTEGER,
                    feedback INTEGER
                )
                """
            )
            conn.commit()

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return round(
            prompt_tokens / 1000 * self.settings.input_cost_per_1k
            + completion_tokens / 1000 * self.settings.output_cost_per_1k,
            6,
        )

    def log(self, **row) -> int:
        row["created_at"] = datetime.now(timezone.utc).isoformat()
        columns = ", ".join(row)
        placeholders = ", ".join("?" for _ in row)
        with closing(sqlite3.connect(self.db_path)) as conn:
            cursor = conn.execute(f"INSERT INTO requests ({columns}) VALUES ({placeholders})", tuple(row.values()))
            conn.commit()
            return cursor.lastrowid

    def feedback(self, request_id: int, score: int) -> bool:
        with closing(sqlite3.connect(self.db_path)) as conn:
            cursor = conn.execute("UPDATE requests SET feedback = ? WHERE id = ?", (score, request_id))
            conn.commit()
            return cursor.rowcount == 1

    def summary(self) -> dict:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                """
                SELECT
                    count(*) AS total_requests,
                    coalesce(sum(blocked), 0) AS blocked_requests,
                    round(coalesce(avg(latency_ms), 0), 1) AS avg_latency_ms,
                    coalesce(sum(prompt_tokens + completion_tokens), 0) AS total_tokens,
                    round(coalesce(sum(cost_usd), 0), 4) AS total_cost_usd,
                    round(avg(CASE WHEN feedback IS NOT NULL THEN feedback END), 2) AS avg_feedback,
                    coalesce(sum(CASE WHEN flags LIKE '%kaynaksız%' THEN 1 ELSE 0 END), 0) AS ungrounded_answers
                FROM requests
                """
            ).fetchone()
            return dict(row)
