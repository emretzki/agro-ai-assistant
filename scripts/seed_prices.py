import random
import sqlite3
import sys
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings

BASE_PRICES = {
    "Domates": 22.0,
    "Biber": 35.0,
    "Patlıcan": 28.0,
    "Salatalık": 18.0,
    "Fındık": 210.0,
    "Buğday": 11.5,
    "Mısır": 9.8,
    "Ayçiçeği": 19.0,
}
MARKETS = ["Antalya", "İstanbul", "Mersin"]


def seed(db_path: str, days: int = 60) -> int:
    random.seed(42)
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    rows = []
    today = date.today()
    for product, base in BASE_PRICES.items():
        drift = random.uniform(-0.004, 0.006)
        for market in MARKETS:
            market_factor = random.uniform(0.95, 1.08)
            for offset in range(days, -1, -1):
                day = today - timedelta(days=offset)
                avg = base * market_factor * (1 + drift) ** (days - offset) * random.uniform(0.97, 1.03)
                rows.append((market, product, day.isoformat(), round(avg * 0.85, 2), round(avg * 1.15, 2), round(avg, 2)))
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("DROP TABLE IF EXISTS prices")
        conn.execute(
            "CREATE TABLE prices (market TEXT, product TEXT, date TEXT, min_price REAL, max_price REAL, avg_price REAL)"
        )
        conn.execute("CREATE INDEX idx_prices_product_date ON prices (product, date)")
        conn.executemany("INSERT INTO prices VALUES (?, ?, ?, ?, ?, ?)", rows)
        conn.commit()
    return len(rows)


if __name__ == "__main__":
    count = seed(get_settings().prices_db_path)
    print(f"{count} fiyat kaydı oluşturuldu")
