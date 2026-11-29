"""Asesor SIMULADO de ahorro, inversión y pensión: educativo y determinista.

- No usa la IA: las cifras salen de la cuenta de la persona y de una fórmula fija de interés compuesto.
- Las tasas son HIPOTÉTICAS y siempre se rotulan así. No son ofertas, no son productos reales,
  no son rendimientos garantizados.
- El asesor solo propone: la persona elige si profundiza, si le interesa un plan o si no.
  Elegir un plan no mueve plata ni activa nada: solo queda registrado en la bitácora.
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from app.belo_price import prices
from app.models import Transfer, User
from app.texts import es_num

DISCLAIMER = ("🧪 Simulación educativa con tasas hipotéticas. No es una recomendación, una oferta ni un rendimiento "
              "garantizado. Tú decides: antes de invertir, consulta con una entidad vigilada.")

# Escenarios de ejemplo (tasa anual efectiva HIPOTÉTICA en USD). No representan ningún producto real.
SCENARIOS = [("Conservador", Decimal("4")), ("Moderado", Decimal("7")), ("Dinámico", Decimal("10"))]
SAVE_SHARE = Decimal("0.10")        # el plan de ejemplo: apartar el 10% de lo que se envía cada mes
EXAMPLE_COLT = Decimal("200000")    # si aún no hay envíos, se usa este envío mensual de ejemplo
CENT = Decimal("0.01")


@dataclass
class AccountSummary:
    transfers: int
    total_colt: Decimal
    total_usd: Decimal
    monthly_usd: Decimal       # envío mensual de referencia (promedio o ejemplo)
    paid_cost_usd: Decimal     # lo que costaron sus envíos con nosotros
    saved_vs_verified_usd: Decimal | None   # ahorro frente al camino verificado más caro (None si no hay datos con fuente)
    is_example: bool


def future_value(monthly: Decimal, annual_pct: Decimal, years: int) -> Decimal:
    """Aporte mensual con interés compuesto mensual. Fórmula fija, en Decimal."""
    n = years * 12
    r = (1 + annual_pct / 100) ** (Decimal(1) / 12) - 1
    if r == 0:
        return (monthly * n).quantize(CENT)
    return (monthly * (((1 + r) ** n - 1) / r)).quantize(CENT, ROUND_HALF_UP)


def summarize(db: Session, user: User) -> AccountSummary:
    done = db.query(Transfer).filter_by(user_id=user.id, status="delivered").all()
    paid, saved, any_verified = Decimal(0), Decimal(0), False
    for t in done:
        opts = (t.quote_snapshot or {}).get("options") or []
        if not opts:
            continue
        ours = Decimal(opts[0]["cost_usd"])
        paid += ours
        verified = [Decimal(o["cost_usd"]) for o in opts[1:] if o.get("verified")]
        if verified:
            any_verified = True
            saved += max(max(verified) - ours, Decimal(0))
    if done:
        total_colt = sum((t.source_amount for t in done), Decimal(0))
        total_usd = sum((t.usd_equiv for t in done), Decimal(0))
        months = max(len({(t.created_at.year, t.created_at.month) for t in done}), 1)
        monthly = total_usd / months
        return AccountSummary(len(done), total_colt, total_usd.quantize(CENT), monthly.quantize(CENT),
                              paid.quantize(CENT), saved.quantize(CENT) if any_verified else None, False)
    monthly = (EXAMPLE_COLT / prices.mid("USDT", "COLt")).quantize(CENT)
    return AccountSummary(0, Decimal(0), Decimal(0), monthly, Decimal(0), None, True)


def _projection_lines(monthly: Decimal, years: int) -> list[str]:
    return [f"• {name} ({es_num(rate, 0)}% anual hipotético): ≈ {es_num(future_value(monthly, rate, years))} USD"
            for name, rate in SCENARIOS]


def advisor_message(s: AccountSummary) -> str:
    save = (s.monthly_usd * SAVE_SHARE).quantize(CENT)
    lines = ["🧭 Tu asesor de plata (simulado)", ""]
    if s.is_example:
        lines += [f"Aún no tienes envíos. Te muestro un ejemplo con un envío de {es_num(EXAMPLE_COLT, 0)} pesos al mes "
                  f"(≈ {es_num(s.monthly_usd)} USD)."]
    else:
        lines += [f"📊 Tu cuenta: {s.transfers} envío(s) por {es_num(s.total_colt, 0)} pesos "
                  f"(≈ {es_num(s.total_usd)} USD). Te costaron {es_num(s.paid_cost_usd)} USD en total."]
        if s.saved_vs_verified_usd is not None:
            lines.append(f"Frente al camino más caro con fuente verificada, te ahorraste ≈ "
                         f"{es_num(s.saved_vs_verified_usd)} USD (estimación).")
    total_5y = save * 60
    lines += ["",
              f"💡 Idea: si apartas el 10% de lo que envías cada mes (≈ {es_num(save)} USD) en dólares digitales, "
              f"en 5 años habrías juntado {es_num(total_5y)} USD sin intereses. Con un rendimiento hipotético podrías llegar a:",
              *_projection_lines(save, 5),
              "",
              "¿Qué quieres hacer? Tú decides; nada se activa solo.",
              "", DISCLAIMER]
    return "\n".join(lines)


def deep_message(s: AccountSummary) -> str:
    save = (s.monthly_usd * SAVE_SHARE).quantize(CENT)
    lines = ["🔍 Más a fondo (simulado)", "",
             f"Mismo ahorro mensual (≈ {es_num(save)} USD) a distintos plazos, escenario moderado de 7% hipotético:"]
    for y in (1, 5, 10, 20):
        lines.append(f"• {y} año(s): aportas {es_num(save * 12 * y)} USD → ≈ {es_num(future_value(save, Decimal(7), y))} USD")
    lines += ["",
              "Cosas que mueven el resultado más que la tasa:",
              "1. Empezar pronto: el interés compuesto premia el tiempo.",
              "2. Las comisiones: 1% al año de comisión se come una parte grande de la ganancia a 20 años.",
              "3. La inflación: en pesos argentinos el poder de compra cae rápido; en dólares, mucho menos.",
              "4. El riesgo: más rendimiento esperado = más subidas y bajadas. Nada sube garantizado.",
              "",
              "🏦 Pensión: en Colombia existen aportes voluntarios a pensión, que pueden tener beneficios "
              "tributarios. Pregúntale a tu fondo cómo funcionan en tu caso.",
              "", DISCLAIMER]
    return "\n".join(lines)


def plan_message(plan: str, s: AccountSummary) -> str:
    save = (s.monthly_usd * SAVE_SHARE).quantize(CENT)
    if plan == "save10":
        return (f"✅ Anotado tu interés en el plan «Apartar 10%» (≈ {es_num(save)} USD al mes).\n"
                "En la versión real te preguntaría en cada envío si quieres apartar esa parte; hoy es solo una "
                "simulación: no se movió plata ni se activó nada.\n\n" + DISCLAIMER)
    if plan == "pension":
        return (f"✅ Anotado tu interés en un aporte voluntario a pensión (ejemplo: {es_num(save)} USD al mes).\n"
                f"A 20 años, con un 7% hipotético: ≈ {es_num(future_value(save, Decimal(7), 20))} USD.\n"
                "Siguiente paso real: hablar con tu fondo de pensiones. Aquí no se movió plata.\n\n" + DISCLAIMER)
    return "👌 Listo, no hago nada. Si cambias de idea, escribe /asesor."


GUIDES = {
    "dolar_peso": ("💵 ¿Dólares o pesos para Marta?",
                   "Si Marta va a gastar la plata ya, pesos argentinos (ARGt) le evitan un cambio más. Si la va a guardar, "
                   "los dólares digitales (USDT0) protegen mejor el poder de compra cuando hay inflación alta. "
                   "Puede tener parte en cada uno y cambiar cuando quiera."),
    "emergencia": ("🛟 Fondo de emergencia",
                   "Antes de invertir, junta un colchón para imprevistos, por ejemplo de 3 a 6 meses de gastos, en algo que "
                   "puedas sacar rápido. Invertir sin colchón obliga a vender en el peor momento."),
    "compuesto": ("📈 Interés compuesto",
                  "Es ganar intereses sobre los intereses. Con aportes pequeños pero constantes, el tiempo pesa más que el "
                  "monto. Escribe /asesor para verlo con números de tu cuenta (simulados)."),
    "pension": ("🏦 Pensión",
                "En Colombia la pensión se ahorra con aportes obligatorios, y además puedes hacer aportes voluntarios, que "
                "pueden tener beneficios tributarios. Revisa cada año tu extracto y las comisiones que te cobran."),
    "estafas": ("🚩 Estafas de “inversión”",
                "Desconfía si te prometen ganancias seguras o muy altas, te apuran, te piden secreto o te piden mandar "
                "plata a una cuenta nueva. Ninguna inversión real garantiza rendimientos."),
}


def guide_message(key: str) -> str:
    title, body = GUIDES[key]
    return f"{title}\n\n{body}\n\n{DISCLAIMER}"
