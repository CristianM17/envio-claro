"""Explicador: redacta en lenguaje simple lo que pasó. Las cifras llegan calculadas; el LLM solo les da voz."""
import json
import logging

from app import llm
from app.config import settings

log = logging.getLogger("explainer")

SYSTEM = ("Explicas un envío de dinero entre países en español colombiano simple, cálido y breve (máximo 5 frases). "
          "Usa SOLO los hechos entregados: no inventes cifras, tiempos ni garantías. Si el modo es SIMULADO, dilo. "
          "Si hubo advertencias de seguridad, menciónalas con respeto. Escribe en texto plano: sin Markdown, sin asteriscos, sin viñetas.")


def template(f: dict) -> str:
    """Explicación determinista: siempre disponible, sirve de respaldo."""
    if f["status"] == "delivered":
        base = (f"Enviaste {f['sent']} a {f['recipient']}. Convertimos tus pesos digitales y {f['recipient']} recibió "
                f"{f['received']}. El costo total fue de {f['cost']} ({f['cost_pct']}) frente al valor justo de Belo.")
        if f["warnings"]:
            base += f" Antes de enviar te advertí: {f['warnings']}; tú decidiste continuar."
        return base + f" Modo de ejecución: {f['mode']}."
    if f["status"] == "failed":
        return f"No pude completar el envío a {f['recipient']}. {f['failure_note']}"
    if f["status"] == "cancelled":
        return f"Cancelaste el envío a {f['recipient']}. No se movió nada."
    return f"El envío a {f['recipient']} quedó detenido: {f['warnings']}. No se movió nada."


def explain(facts: dict) -> str:
    if llm.provider() == "none":
        return template(facts)
    try:
        out = llm.text(settings.model_explainer, SYSTEM,
                       "Hechos:\n" + json.dumps(facts, ensure_ascii=False, default=str), max_tokens=350)
        return out.replace("**", "").replace("__", "") or template(facts)
    except Exception as e:
        log.warning("Explicador LLM falló (%s); uso plantilla", e)
        return template(facts)
