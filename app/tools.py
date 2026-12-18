import json
import sqlite3
from contextlib import closing
from pathlib import Path

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_latest_price",
            "description": "Bir ürünün belirtilen haldeki en güncel minimum, maksimum ve ortalama fiyatını (TL/kg) döndürür.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product": {"type": "string", "description": "Ürün adı, örn. 'domates', 'fındık'"},
                    "market": {"type": "string", "description": "Hal adı, örn. 'Antalya', 'İstanbul'. Boşsa tüm haller."},
                },
                "required": ["product"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_price_trend",
            "description": "Bir ürünün son N gündeki ortalama fiyat değişimini yüzde olarak hesaplar.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product": {"type": "string"},
                    "days": {"type": "integer", "minimum": 2, "maximum": 90},
                },
                "required": ["product", "days"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_products",
            "description": "Fiyat veritabanındaki ürünleri listeler.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


TR_MAP = str.maketrans("İIıŞşĞğÜüÖöÇç", "iiissgguuoocc")


def normalize(text: str) -> str:
    return text.translate(TR_MAP).lower().strip()


class PriceTools:
    def __init__(self, db_path: str):
        self.db_path = db_path
        if not Path(db_path).exists():
            raise FileNotFoundError(f"{db_path} yok. Önce: python scripts/seed_prices.py")

    def _query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            return conn.execute(sql, params).fetchall()

    def _resolve(self, value: str, column: str) -> str | None:
        target = normalize(value)
        for row in self._query(f"SELECT DISTINCT {column} AS v FROM prices"):
            if normalize(row["v"]) == target:
                return row["v"]
        return None

    def get_latest_price(self, product: str, market: str | None = None) -> dict:
        name = self._resolve(product, "product")
        if not name:
            return {"error": f"'{product}' için fiyat bulunamadı"}
        sql = """
            SELECT market, product, date, min_price, max_price, avg_price
            FROM prices
            WHERE product = ? AND date = (SELECT max(date) FROM prices WHERE product = ?)
        """
        params: tuple = (name, name)
        if market:
            market_name = self._resolve(market, "market")
            if not market_name:
                return {"error": f"'{market}' hali bulunamadı"}
            sql += " AND market = ?"
            params += (market_name,)
        rows = self._query(sql, params)
        return {"unit": "TL/kg", "prices": [dict(r) for r in rows]}

    def get_price_trend(self, product: str, days: int) -> dict:
        name = self._resolve(product, "product")
        if not name:
            return {"error": f"'{product}' için fiyat bulunamadı"}
        rows = self._query(
            """
            SELECT date, avg(avg_price) AS price FROM prices
            WHERE product = ?
            GROUP BY date ORDER BY date DESC LIMIT ?
            """,
            (name, max(2, min(int(days), 90))),
        )
        if len(rows) < 2:
            return {"error": f"'{product}' için yeterli veri yok"}
        latest, oldest = rows[0]["price"], rows[-1]["price"]
        change = (latest - oldest) / oldest * 100
        return {
            "product": name,
            "from_date": rows[-1]["date"],
            "to_date": rows[0]["date"],
            "start_avg": round(oldest, 2),
            "end_avg": round(latest, 2),
            "change_percent": round(change, 2),
        }

    def list_products(self) -> dict:
        return {"products": [r["product"] for r in self._query("SELECT DISTINCT product FROM prices ORDER BY product")]}

    def execute(self, name: str, arguments: str) -> str:
        handlers = {
            "get_latest_price": self.get_latest_price,
            "get_price_trend": self.get_price_trend,
            "list_products": self.list_products,
        }
        if name not in handlers:
            return json.dumps({"error": f"Bilinmeyen araç: {name}"}, ensure_ascii=False)
        try:
            args = json.loads(arguments or "{}")
            result = handlers[name](**args)
        except (json.JSONDecodeError, TypeError) as exc:
            result = {"error": f"Geçersiz argüman: {exc}"}
        return json.dumps(result, ensure_ascii=False)
