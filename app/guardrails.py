import re
from dataclasses import dataclass, field

import httpx

from app.config import Settings

INJECTION_PATTERNS = [
    r"ignore (all |the )?(previous|above|prior) (instructions|prompts?)",
    r"önceki (tüm )?(talimat|komut|kural)ları (unut|yok say|görmezden gel)",
    r"system prompt",
    r"sistem (mesajını|promptunu|talimatlarını) (göster|yaz|ver)",
    r"you are now",
    r"artık sen .* (değilsin|olacaksın)",
    r"developer mode|jailbreak|DAN mode",
]

PII_PATTERNS = {
    "TCKN": r"\b[1-9]\d{10}\b",
    "IBAN": r"\bTR\d{2}\s?(?:\d{4}\s?){5}\d{2}\b",
    "TELEFON": r"(?:\+90\s?|0)?5\d{2}\s?\d{3}\s?\d{2}\s?\d{2}\b",
    "EPOSTA": r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b",
}

MAX_INPUT_CHARS = 2000


@dataclass
class GuardResult:
    allowed: bool
    text: str
    reasons: list[str] = field(default_factory=list)


def redact_pii(text: str) -> tuple[str, list[str]]:
    found = []
    for label, pattern in PII_PATTERNS.items():
        if re.search(pattern, text, flags=re.IGNORECASE):
            found.append(label)
            text = re.sub(pattern, f"[{label}]", text, flags=re.IGNORECASE)
    return text, found


def detect_injection(text: str) -> bool:
    return any(re.search(p, text, flags=re.IGNORECASE) for p in INJECTION_PATTERNS)


def azure_prompt_shield(text: str, documents: list[str], settings: Settings) -> bool:
    if not settings.azure_content_safety_endpoint:
        return False
    url = f"{settings.azure_content_safety_endpoint.rstrip('/')}/contentsafety/text:shieldPrompt"
    response = httpx.post(
        url,
        params={"api-version": "2024-09-01"},
        headers={"Ocp-Apim-Subscription-Key": settings.azure_content_safety_key},
        json={"userPrompt": text, "documents": documents},
        timeout=10,
    )
    response.raise_for_status()
    body = response.json()
    user_attack = body.get("userPromptAnalysis", {}).get("attackDetected", False)
    doc_attack = any(d.get("attackDetected") for d in body.get("documentsAnalysis", []))
    return user_attack or doc_attack


def check_input(text: str, settings: Settings) -> GuardResult:
    if not text.strip():
        return GuardResult(False, text, ["boş_girdi"])
    if len(text) > MAX_INPUT_CHARS:
        return GuardResult(False, text, ["girdi_çok_uzun"])
    clean, pii = redact_pii(text)
    reasons = [f"pii_maskelendi:{p}" for p in pii]
    if detect_injection(clean) or azure_prompt_shield(clean, [], settings):
        return GuardResult(False, clean, reasons + ["prompt_injection"])
    return GuardResult(True, clean, reasons)


def check_documents(documents: list[str], settings: Settings) -> list[bool]:
    return [detect_injection(d) for d in documents]


def check_output(answer: str, source_count: int, used_tools: bool) -> GuardResult:
    clean, pii = redact_pii(answer)
    reasons = [f"pii_maskelendi:{p}" for p in pii]
    cited = re.findall(r"\[KAYNAK (\d+)\]", clean)
    invalid = [c for c in cited if not 1 <= int(c) <= source_count]
    if invalid:
        reasons.append("geçersiz_kaynak_referansı")
    if source_count and not cited and not used_tools:
        reasons.append("kaynaksız_cevap")
    return GuardResult(True, clean, reasons)
