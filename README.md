# Envío claro · Reto Belo "Plata sin fronteras" (Hackathon 30X)

Mandar plata de Colombia a Argentina sabiendo **cuánto cuesta, cuánto llega y cuándo llega**, con alguien cuidándote de las estafas. Andrés (Medellín) le envía a su mamá Marta (Córdoba).

**Principio:** la IA interpreta y explica; una regla fija decide el riesgo; **la persona confirma cada envío**. Nada se mueve solo. Cada paso queda en una bitácora con hashes encadenados (recibo verificable).

```
frase → intérprete → cotización (Belo) + comparación → revisión de riesgo → confirmación con botones
      → conversión + envío (adaptador) → aviso a la receptora → explicación + recibo
```

## Estado: modo simulado de punta a punta

| Qué es real | Qué es simulado |
|---|---|
| Precios de referencia: API pública de Belo (`/public/price`), con caché y foto local de respaldo | Saldos y transacciones (no hay blockchain): el recibo lo declara "Modo SIMULADO" |
| **Cotización del swap: lectura on-chain del pool real de Curve en Arbitrum** (comisión e impacto de precio incluidos); si no hay red, precios de Belo | |
| Tasas de conversión, spread de Belo, comisión de pool configurable | Hashes de transacción (prefijo `0xsim`) |
| Reglas de riesgo, límites, idempotencia y bitácora encadenada | El gas (estimación fija) y el tiempo de llegada (estimación) |

⚠️ **Los costos de los otros caminos (banco, remesadora, exchange) en `data/competitors.yaml` son marcadores ilustrativos sin fuente.** El bot y el recibo los rotulan así. Hay que reemplazarlos por datos públicos con fuente antes de la entrega, o borrarlos.

Ejecución on-chain: `ADAPTER=onchain` firma swaps reales en el pool de Curve y transferencias ERC-20 de los tokens de Twin, contra un **fork local de Arbitrum (Anvil)**. Despliegue: ver `deploy/AWS.md`.

Pendiente: onboarding pulido y exportación PDF.

## Cómo correrlo

Requiere Python 3.12.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # Linux/Mac: cp .env.example .env
uvicorn app.main:app --reload
```

Documentación interactiva: http://127.0.0.1:8000/docs

### Variables de `.env` (todas opcionales)

| Variable | Qué hace |
|---|---|
| `ANTHROPIC_API_KEY` | Activa Claude para interpretar y explicar. Sin ella, reglas locales y plantillas (mismo resultado de demo) |
| `TELEGRAM_BOT_TOKEN` | Activa el bot. Sin él, todo funciona por la API REST |
| `PUBLIC_BASE_URL` | Base de los enlaces de recibo que manda el bot |
| `ONCHAIN_QUOTES` | `true` lee el pool real de Curve (solo consulta); `false` usa solo precios de Belo |
| `LLM_PROVIDER`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `AWS_*` | Proveedor de IA (`auto` usa el primero con credenciales). `python scripts/check_llm.py` lo valida |
| `BELO_PRICE_OFFLINE` | `true` = solo la foto local de precios (demo sin internet) |

Los secretos viven solo en `.env` (ya está en `.gitignore`).

### Telegram (dos teléfonos o dos cuentas para la demo completa)
1. Crea el bot con @BotFather y pon el token en `TELEGRAM_BOT_TOKEN`; reinicia el servidor.
2. **Andrés:** escribe `/start` al bot. Verás el onboarding y el botón "Probar con un envío mínimo".
3. **Marta:** desde otra cuenta de Telegram, escribe `/soy_marta` al mismo bot. Ahí le llegará el aviso.
4. Andrés escribe: *«Mándale 200 mil pesos a mi mamá»*. Otros comandos: `/saldo`.

### Validar la IA (Bedrock) y el estado del bot
- `GET /health` muestra `llm` (anthropic | bedrock | none) y `telegram` (`running`, `username`, `error`).
- `python scripts/check_bedrock.py` valida Bedrock paso a paso (modelos disponibles, prueba de texto y de tool use) e imprime qué poner en `.env`.

### Ejecución on-chain en un fork local de Arbitrum
1. Con Docker Desktop encendido: `docker compose -f docker-compose.anvil.yml up -d` (responde `0xa4b1` en `localhost:8545`).
2. En `.env`: `ADAPTER=onchain` (borra `envio_claro.db` si cambias de modo).
3. `python scripts/fund_fork.py` fondea la billetera de prueba con COLt tomado del pool (no cuesta nada).
4. Arranca el servidor y envía: el recibo dirá "Ejecutado en: fork local de Arbitrum" con hashes reales del fork.

Las pruebas `tests/test_onchain_fork.py` usan este fork y se omiten solas si no está encendido.

## Guion de la demo (sin Telegram, por la API)

```bash
# 1) Pedido en lenguaje natural, cotización y revisión de seguridad
curl -X POST localhost:8000/transfers/parse -H "content-type: application/json" -d '{"text":"Mándale 200 mil pesos a mi mamá"}'
curl -X POST localhost:8000/transfers/1/quote
# 2) Confirmar (la persona decide)
curl -X POST localhost:8000/transfers/1/confirm
# 3) Recibo para la persona: abre el receipt_url de la respuesta (página /t/<token>)
# 4) Guardián: repite el mismo pedido -> riesgo alto "envío repetido"; confirm exige {"acknowledge_risk": true}
# 5) Anti-estafa: "Manda 300.000 a mi sobrino, es urgente, no le digas a nadie, cambió de cuenta"
```

## Riesgo y límites (reglas deterministas, `app/risk.py`)

| Situación | Resultado |
|---|---|
| Envío repetido (mismo destinatario y monto, < 10 min) | Alto: pide reconocer el riesgo |
| Presión de secreto, cuenta nueva o autoridad | Alto: pide reconocer el riesgo |
| Urgencia | Medio (alto si el destinatario es nuevo) |
| Destinatario nuevo / monto > 3× lo habitual | Medio |
| Más de 1.000 USD por envío o 1.500 USD en 24 h | Bloqueado, sin confirmación posible |
| Deslizamiento > 1% entre cotización y ejecución | Se cancela el paso y se explica que no se movió la plata |

Las señales de presión se detectan siempre con palabras clave; si hay Claude, se **unen** a las que marque el modelo. El LLM nunca puede esconder una señal.

## Pruebas

```bash
pytest -q
```
51 pruebas: intérprete, riesgo, flujo completo (feliz, ARGt, duplicado, estafa, límites, deslizamiento, saldo, idempotencia), API, recibo y lógica del bot. Corren sin API key ni red.

## Liquidez real del pool (importante)
El pool COLt/USDT0 de Twin en Arbitrum tiene hoy ≈ 1.137 USDT0: sirve para envíos pequeños (200.000 COLt cuestan ≈ 0,08%), pero un millón de COLt ya pierde ≈ 3,5% por impacto de precio. El comparador lo muestra; si el pool no alcanza, el envío se detiene y se explica.

## Estructura

```
app/
  main.py          API FastAPI y página de recibo
  transfers.py     máquina de estados del envío (único que ejecuta)
  interpreter.py   frase -> pedido estructurado (Claude o reglas locales)
  quoter.py        comparador de caminos con Decimal
  risk.py          riesgo y límites, Python puro
  explainer.py     explicación en lenguaje simple
  belo_price.py    cliente de la API pública de precios de Belo
  curve.py         lectura on-chain del pool real de Curve (web3)
  swaps.py         única fuente de cotización de swaps (cotiza y ejecuta con lo mismo)
  llm.py           IA intercambiable: Anthropic, OpenAI o Bedrock
  adapters/        BankingAdapter + SimAdapter (tasas reales de Belo)
  telegram_bot.py  bot con botones
  audit.py         bitácora encadenada
  templates/       recibo web
data/              foto de precios y rutas de comparación
_archivo_agentico/ código del reto agéntico (archivado)
```
