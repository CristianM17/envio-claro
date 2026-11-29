"""Intérprete: convierte una frase libre en un pedido estructurado. NO decide ni ejecuta nada.

Las señales de presión (urgencia, secreto, cuenta nueva, autoridad) se detectan SIEMPRE con palabras clave
y, si hay LLM, se UNEN con las que marque el modelo. Así el LLM puede aportar señales, pero nunca esconderlas.
"""
import logging
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from app import llm
from app.config import settings

log = logging.getLogger("interpreter")

SIGNALS = ["urgency", "secrecy", "new_account", "authority"]
SIGNAL_PATTERNS = {
    "urgency": r"urgent|ya mismo|ahora mismo|de inmediato|lo antes posible|hoy mismo|corre|rápido|rapido|no hay tiempo",
    "secrecy": r"no le digas|no le cuentes|no avises|no menciones|que nadie sepa|secreto|entre nosotros",
    "new_account": r"cuenta nueva|nueva cuenta|otra cuenta|cambi[oó] de cuenta|cambi[eé] de cuenta|nuevo n[uú]mero|nueva billetera",
    "authority": r"polic[ií]a|fiscal[ií]a|dian\b|multa|abogado|embargo|soporte t[eé]cnico|me llam[oó] el banco",
}
RELATIONS = {"mi", "mí", "tío", "tio", "tía", "tia", "primo", "prima", "sobrino", "sobrina", "amigo", "amiga",
             "hermano", "hermana", "papá", "papa", "mamá", "mama", "abuela", "abuelo", "la", "el"}
STOP = {"argentina", "colombia", "cuenta", "una", "un", "córdoba", "cordoba", "buenos", "aires", "dólares",
        "dolares", "pesos", "usd", "cop", "ars", "mi", "su"}


@dataclass
class TransferIntent:
    amount: Decimal                # monto tal como lo dijo la persona
    currency: str                  # "COP": cuánto envía | "USD": cuánto quiere que llegue
    recipient_text: str | None     # nombre o relación tal como aparece ("mi mamá", "Pedro")
    dest_token: str = "USDT0"      # USDT0 (dólares digitales) | ARGt (pesos argentinos digitales)
    signals: set[str] = field(default_factory=set)
    source: str = "fallback"       # "llm" | "fallback"

    def to_dict(self) -> dict:
        return {"amount": str(self.amount), "currency": self.currency, "recipient_text": self.recipient_text,
                "dest_token": self.dest_token, "signals": sorted(self.signals), "source": self.source}


class InterpretError(Exception):
    pass


# ---------------------------------------------------------------- reglas locales (siempre disponibles)

_NUM = re.compile(r"(\d{1,3}(?:[.,]\d{3})+(?!\d)|\d+(?:[.,]\d+)?)\s*(millones|mill[oó]n|mil|k)?", re.I)
_MULT = {"mil": 1000, "k": 1000, "millones": 1_000_000, "millón": 1_000_000, "millon": 1_000_000}


def parse_amount(text: str) -> tuple[Decimal, str] | None:
    """Devuelve (monto, moneda) o None. '200 mil pesos' -> (200000, COP); '1,5 millones' -> (1500000, COP)."""
    m = _NUM.search(text)
    if not m:
        return None
    raw, mult = m.group(1), (m.group(2) or "").lower()
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):   # 200.000 o 1.200.000: son separadores de miles
        value = Decimal(re.sub(r"[.,]", "", raw))
    else:
        value = Decimal(raw.replace(",", "."))
    value *= _MULT.get(mult, 1)
    if value == value.to_integral_value():
        value = value.quantize(Decimal(1))
    after = text[m.end(): m.end() + 25].lower()
    if re.search(r"d[oó]lar|usd|us\$|usdt", after):
        currency = "USD"
    elif re.search(r"peso|cop|colombian", after):
        currency = "COP"
    else:
        currency = "USD" if re.search(r"d[oó]lar|usd|us\$", text.lower()) and "peso" not in text.lower() else "COP"
    return value, currency


def detect_signals(text: str) -> set[str]:
    t = text.lower()
    return {s for s, pat in SIGNAL_PATTERNS.items() if re.search(pat, t)}


def detect_dest_token(text: str) -> str:
    return "ARGt" if re.search(r"pesos argentinos|argt|\bars\b|en pesos (?:para|a) ", text.lower()) else "USDT0"


_CUT = {"en", "es", "por", "que", "y", "con", "de", "del", "hoy", "ya", "para", "porque"}
_REL_ONLY = RELATIONS - {"mi", "mí", "la", "el"}


def extract_recipient(text: str) -> str | None:
    """Nombre o relación que sigue a un "a"/"para" (se prueba de atrás hacia adelante)."""
    for m in reversed(list(re.finditer(r"(?<!\w)(?:a|para)\s+([^,.;]+)", text, re.I))):
        words = []
        for w in m.group(1).split():
            if w.lower() in _CUT:
                break
            words.append(w)
        words = words[:3]
        names = [w for w in words if w[0].isupper() and w.lower() not in STOP]
        if names:
            return names[0]
        rel = [w for w in words if w.lower() in _REL_ONLY]
        if rel:
            return "mi " + rel[-1].lower()
    return None


def fallback_interpret(text: str) -> TransferIntent:
    parsed = parse_amount(text)
    if not parsed:
        raise InterpretError("No encontré el monto. Dime cuánto quieres enviar, por ejemplo: 200 mil pesos.")
    amount, currency = parsed
    return TransferIntent(amount, currency, extract_recipient(text), detect_dest_token(text),
                          detect_signals(text), "fallback")


# ---------------------------------------------------------------- LLM (opcional)

TOOL = {
    "name": "create_transfer",
    "description": "Convierte el pedido de envío de dinero en datos estructurados. Solo interpreta; no ejecuta nada.",
    "input_schema": {
        "type": "object",
        "properties": {
            "amount": {"type": "string", "description": "Monto como número decimal en texto, sin separadores de miles"},
            "currency": {"type": "string", "enum": ["COP", "USD"],
                         "description": "COP si dice cuánto envía en pesos; USD si dice cuánto quiere que llegue en dólares"},
            "recipient_text": {"type": "string", "description": "Nombre o relación como la dijo la persona"},
            "signals": {"type": "array", "items": {"type": "string", "enum": SIGNALS},
                        "description": "Señales de presión o posible estafa presentes en el mensaje"}},
        "required": ["amount", "currency", "signals"]}}

SYSTEM = ("Eres el intérprete de un servicio de envíos de dinero de Colombia a Argentina. Conviertes la frase de la "
          "persona en datos estructurados llamando a create_transfer. No decides, no apruebas y no ejecutas. "
          "Marca en `signals` cualquier presión de urgencia, pedido de secreto, cambio de cuenta o suplantación de autoridad.")


def interpret(text: str, known_recipients: list[str] | None = None) -> TransferIntent:
    kw = fallback_interpret_safe(text)
    if llm.provider() == "none":
        return _need(kw)
    try:
        data = llm.tool_call(settings.model_interpreter,
                             SYSTEM + f" Destinatarios conocidos: {', '.join(known_recipients or []) or 'ninguno'}.",
                             text, TOOL)
        amount = Decimal(str(data["amount"]))
        if amount <= 0:
            raise ValueError("monto no positivo")
        currency = data["currency"]
        if kw and (kw.amount != amount or kw.currency != currency):
            # El modelo y las reglas leen montos distintos: con plata de por medio no se adivina, se pregunta.
            raise InterpretError("No estoy seguro del monto. ¿Me lo escribes con números? Por ejemplo: «200.000 pesos».")
        llm_signals = {s for s in data.get("signals", []) if s in SIGNALS}
        keyword_signals = kw.signals if kw else detect_signals(text)
        # La moneda de llegada solo cambia si la persona la pidió de forma explícita: el modelo no la decide.
        return TransferIntent(amount, currency, data.get("recipient_text") or (kw.recipient_text if kw else None),
                              detect_dest_token(text), llm_signals | keyword_signals, "llm")
    except InterpretError:
        raise  # aclaración pedida a la persona: no se esconde detrás del respaldo
    except Exception as e:  # la demo no se puede caer por la API
        log.warning("Intérprete LLM falló (%s); uso reglas locales", e)
        return _need(kw)


def fallback_interpret_safe(text: str) -> TransferIntent | None:
    try:
        return fallback_interpret(text)
    except InterpretError:
        return None


def _need(intent: TransferIntent | None) -> TransferIntent:
    if intent is None:
        raise InterpretError("No encontré el monto. Dime cuánto quieres enviar, por ejemplo: 200 mil pesos.")
    return intent
