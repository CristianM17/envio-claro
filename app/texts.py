"""Textos para la persona. Todas las cifras llegan ya calculadas: aquí solo se les da forma."""
from decimal import Decimal

TOKEN_NAMES = {"USDT0": "dólares digitales (USDT0)", "ARGt": "pesos argentinos digitales (ARGt)", "COLt": "pesos colombianos digitales (COLt)"}
RISK_ICON = {"low": "🟢", "medium": "🟠", "high": "🔴"}

ONBOARDING = [
    "👋 Hola, soy Envío claro. Te ayudo a mandar plata de Colombia a Argentina sabiendo cuánto cuesta, "
    "cuánto llega y cuándo llega.",
    "💵 ¿Qué es un dólar digital? Es un dólar que vive en internet (USDT0). Vale lo mismo que un dólar, lo "
    "puedes mandar en minutos a cualquier billetera y no depende de que un banco esté abierto.\n\n"
    "Tus pesos colombianos digitales (COLt) se convierten a dólares digitales, viajan, y quien los recibe puede "
    "dejarlos en dólares o cambiarlos a pesos argentinos.",
    "🛡️ Tú mandas siempre: yo te muestro el costo y te cuido de estafas, pero nada se envía sin tu confirmación.\n\n"
    "Escríbeme lo que quieres hacer, por ejemplo:\n«Mándale 200 mil pesos a mi mamá»\n\n"
    "Comandos: /saldo para ver tu saldo · /ayuda para ver ejemplos.\n"
    "Empieza con un envío mínimo para ver cómo funciona 👇",
]

HELP = (
    "ℹ️ Cómo usar Envío claro\n\n"
    "Escríbeme en tus palabras a quién y cuánto quieres mandar:\n"
    "• «Mándale 200 mil pesos a mi mamá»\n"
    "• «Envía 50.000 a Marta en pesos argentinos»\n\n"
    "Antes de enviar te muestro cuánto cuesta, cuánto llega, cuánto tarda y una revisión de seguridad. "
    "Nada sale sin que pulses ✅ Confirmar.\n\n"
    "/asesor · ideas de ahorro, inversión y pensión (simulado)\n/aprende · guías de 1 minuto\n"
    "/saldo · ver tu saldo\n/soy_marta · si eres quien recibe el dinero"
)

MARTA_WELCOME = (
    "Hola Marta 💌 Quedaste registrada como quien recibe.\n"
    "Cuando Andrés te envíe plata, aquí te aviso cuánto llegó y te dejo el recibo. No tienes que hacer nada más."
)


def es_num(x: Decimal, decimals: int = 2) -> str:
    """1234567.891 -> '1.234.567,89' (formato colombiano)."""
    s = f"{Decimal(x):,.{decimals}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def money(x: Decimal, token: str) -> str:
    decimals = 0 if token in ("COLt", "COP", "ARS") else 2
    return f"{es_num(x, decimals)} {token}"


def quote_message(sender: str, recipient: str, comp: dict, risk_level: str, risk_reasons: list[str],
                  blocked: bool, link: str, mode_label: str = "SIMULADO") -> str:
    ours = comp["options"][0]
    dest = comp["dest_token"]
    lines = [
        f"📨 Envío a {recipient}",
        f"Envías: {money(Decimal(comp['source_amount']), 'COLt')} (≈ pesos colombianos)",
        f"{recipient} recibe: ≈ {money(Decimal(ours['received_dest']), dest)}"
        + (f" (≈ {es_num(Decimal(ours['ars_equiv']), 0)} pesos argentinos al cambio de Belo)" if dest == "USDT0" else ""),
        f"Costo total: {es_num(Decimal(ours['cost_usd']))} USD ({es_num(Decimal(ours['cost_pct']))}%)",
        f"Llega en: {ours['eta']}",
        "",
        "Comparación (recibe en USD, costo en USD):",
    ]
    for o in comp["options"]:
        tag = o["source"] if o["live"] else \
            ("estimación" if o["verified"] else "estimación ilustrativa, sin fuente verificada")
        mark = "✅" if o["live"] else "•"
        lines.append(f"{mark} {o['name']}: recibe {es_num(Decimal(o['received_usd']))} · costo "
                     f"{es_num(Decimal(o['cost_usd']))} · {o['eta']} ({tag})")
    lines += ["", f"{RISK_ICON[risk_level]} Revisión de seguridad: " + "; ".join(risk_reasons)]
    if blocked:
        lines.append("\n🛑 No puedo enviar este monto por tus límites de seguridad.")
    lines += ["", f"Precios de referencia de Belo: {'en vivo' if comp['price_source'] == 'live' else 'foto guardada'}. "
              f"Modo de ejecución: {mode_label}."]
    return "\n".join(lines)


def recipient_message(sender: str, recipient: str, amount: Decimal, token: str, ars: Decimal | None) -> str:
    extra = f" (≈ {es_num(ars, 0)} pesos argentinos)" if ars and token == "USDT0" else ""
    return (f"Hola {recipient} 👋 {sender} te envió {money(amount, token)}{extra}.\n"
            "Ya están en tu billetera. Puedes dejarlos en dólares digitales o cambiarlos a pesos cuando quieras.")


def delivered_message(summary: str, link: str) -> str:
    return (f"{summary}\n\n🧾 Seguimiento y recibo verificable:\n{link}\n\n"
            "💡 ¿Quieres ver cómo sacarle más provecho a tu plata? Escribe /asesor (simulación educativa).")
