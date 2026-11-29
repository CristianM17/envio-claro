# Envío claro · Reto Belo "Plata sin fronteras" (Hackathon 30X)

Mandar plata de Colombia a Argentina sabiendo **cuánto cuesta, cuánto llega y cuándo llega**, con alguien cuidándote de las estafas. Andrés, en Medellín, le envía a su mamá Marta, en Córdoba.

**Principio:** la IA interpreta y explica, una regla fija decide el riesgo y **la persona confirma cada envío**. Nada se mueve solo y cada paso queda en una bitácora con hashes encadenados (recibo verificable).

- 🎬 Guion de demo y pitch: [`DEMO.md`](DEMO.md)
- 📐 Especificación: [`SPEC.md`](SPEC.md)
- ☁️ Despliegue: [`deploy/AWS.md`](deploy/AWS.md)

## Qué es
| Pieza | Para quién |
|---|---|
| **Bot de Telegram**: pedir en una frase, comparar costos, revisión de seguridad, confirmar con botones | Andrés |
| **Página de seguimiento y recibo** (`/t/{token}`): línea de tiempo, costo desglosado, bitácora encadenada, guardar como PDF | Andrés y evaluadores |
| **Aviso a la receptora** por Telegram cuando llega el dinero | Marta |
| **Asesor simulado** (`/asesor`, `/aprende`): ideas de ahorro, inversión y pensión con proyecciones de su propia cuenta. Las tasas son hipotéticas y rotuladas, la fórmula es fija (`app/advisor.py`, sin IA) y la persona decide: elegir un plan solo queda en la bitácora y no mueve plata | Andrés |

## Arquitectura

```
Telegram / API REST
   │  frase en lenguaje natural
   ▼
interpreter.py ── IA (OpenAI / Anthropic / Bedrock) o reglas locales → pedido estructurado (monto en Decimal)
   │
   ▼
quoter.py ── precios de Belo (API pública, caché 60 s + foto de respaldo)
   │        + cotización on-chain del pool real Curve COLt/USDT0 (Arbitrum, get_dy)
   │        + rutas de comparación (data/competitors.yaml, rotuladas como estimación)
   ▼
risk.py ── reglas deterministas: duplicados, señales de estafa, límites  (la IA solo suma señales, nunca quita)
   │
   ▼
👤 Confirmar (botón)  ← nada avanza sin esto
   │
   ▼
transfers.py (máquina de estados, idempotency_key por paso) ──► adaptador
   │                                                              ├─ sim: saldos simulados, tasas reales de Belo
   │                                                              └─ onchain: swap en Curve + transferencia ERC-20 (fork de Arbitrum)
   ▼
notify.py → aviso a Marta · explainer.py → resumen simple · audit.py → bitácora con hashes encadenados
```

**Stack:** FastAPI, SQLAlchemy con SQLite, Jinja2, python-telegram-bot (polling), web3.py, Docker y Caddy (HTTPS).

## Qué es real y qué es simulado
| Real | Simulado o estimado |
|---|---|
| Precios de referencia de la API pública de Belo (`/public/price`) | En `ADAPTER=sim`: saldos y transacciones (hashes `0xsim…`). El recibo lo declara |
| Cotización del swap leída del **pool real de Curve COLt/USDT0 en Arbitrum** | Gas (estimación fija) y tiempo de llegada (estimación) |
| En `ADAPTER=onchain`: swaps y transferencias firmadas contra los contratos reales de Twin y Curve, **en un fork local de Arbitrum (Anvil)** | El fork no es la red pública: sus hashes no salen en un explorador |
| Reglas de riesgo, límites, idempotencia y bitácora | Costos de la competencia: estimaciones con fuente y fecha (`data/competitors.yaml`) |

Verificado en el fork el 28 nov: se enviaron 200.000 COLt, se cotizaron 57,448012 USDT0 y llegaron exactamente esos.

**Liquidez real del pool** (medida el 28 nov): ≈ 1.137 USDT0. 200.000 COLt cuestan ≈ 0,08% frente al precio medio de Belo, 1 millón de COLt pierde ≈ 3,5% y 2 millones pierden ≈ 9,4%. Sirve para envíos pequeños. El comparador muestra el impacto real, y si el pool no alcanza, el envío se detiene y se explica por qué.

## Cómo correrlo

Requiere Python 3.12.

```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # Linux/Mac: cp .env.example .env
uvicorn app.main:app
```

- Documentación interactiva: http://127.0.0.1:8000/docs
- Estado: http://127.0.0.1:8000/health, que muestra `llm`, `telegram` y, en modo on-chain, `chain.fork_age_min`.

**Con Docker:** `docker compose up -d --build` levanta la app y Caddy. Agrega `--profile fork` para incluir Anvil.

### Variables de `.env` (todas opcionales; ver `.env.example`)
| Variable | Qué hace |
|---|---|
| `ADAPTER` | `sim` (por defecto) u `onchain` |
| `LLM_PROVIDER` | `openai`, `anthropic`, `bedrock`, `none` o `auto`. Sin IA, el intérprete usa reglas locales y la demo sale igual |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `AWS_*` | Credenciales del proveedor. Se validan con `python scripts/check_llm.py` |
| `MODEL_INTERPRETER`, `MODEL_EXPLAINER` | Modelos que usa el proveedor activo |
| `TELEGRAM_BOT_TOKEN` | Activa el bot. Sin él, todo funciona por la API REST |
| `PUBLIC_BASE_URL` | Base de los enlaces de recibo que manda el bot |
| `ONCHAIN_QUOTES` | `true` lee el pool real de Curve (solo consulta) |
| `BELO_PRICE_OFFLINE` | `true` usa solo la foto local de precios (demo sin internet) |

Los secretos viven solo en `.env`, que está en `.gitignore`.

### Telegram (dos cuentas)
1. Crea el bot con @BotFather, pon el token en `TELEGRAM_BOT_TOKEN` y arranca el servidor. El log debe mostrar "✅ Bot de Telegram listo".
2. **Andrés** escribe `/start`: le aparece el onboarding de 3 mensajes y el botón "Probar con un envío mínimo".
3. **Marta**, desde otra cuenta, escribe `/soy_marta`: ahí le llegan los avisos.
4. Andrés escribe *«Mándale 200 mil pesos a mi mamá»*. Otros comandos: `/saldo` y `/ayuda`.

Si quedó vinculada la persona equivocada: apaga el servidor, borra `envio_claro.db` y arranca de nuevo.

### On-chain en un fork local de Arbitrum
1. Con Docker encendido: `docker compose -f docker-compose.anvil.yml up -d`.
2. En `.env`: `ADAPTER=onchain`. Si cambias de modo, borra `envio_claro.db`.
3. `python scripts/fund_fork.py` fondea la billetera de prueba de Anvil con COLt del pool. No cuesta nada.
4. Haz un envío: el recibo dirá "Ejecutado en: fork local de Arbitrum".

El fork caduca porque el RPC público no es de archivo. Para reiniciarlo: `down`, `up -d` y `fund_fork.py`.

## Demo por la API (sin Telegram)
```bash
curl -X POST localhost:8000/transfers/parse -H "content-type: application/json" -d '{"text":"Mándale 200 mil pesos a mi mamá"}'
curl -X POST localhost:8000/transfers/1/quote
curl -X POST localhost:8000/transfers/1/confirm         # la persona decide; abre el receipt_url de la respuesta
# Duplicado: repite el pedido → riesgo alto; confirm exige {"acknowledge_risk": true}
# Anti-estafa: "Manda 300.000 a mi sobrino, es urgente, no le digas a nadie, cambió de cuenta"
```

## Riesgo y límites (reglas deterministas, `app/risk.py`)
| Situación | Resultado |
|---|---|
| Envío repetido (mismo destinatario y monto, menos de 10 min) | Alto: pide reconocer el riesgo |
| Presión de secreto, cuenta nueva o autoridad | Alto: pide reconocer el riesgo |
| Urgencia | Medio (alto si el destinatario es nuevo) |
| Destinatario nuevo, o monto mayor a 3 veces lo habitual | Medio |
| Más de 1.000 USD por envío o 1.500 USD en 24 h | Bloqueado, sin confirmación posible |
| Deslizamiento mayor a 1% entre cotización y ejecución | Se cancela el paso y se explica que no se movió la plata |

Las señales de presión siempre se detectan con palabras clave, y si hay IA, se **suman** las que marque el modelo. La IA nunca puede esconder una señal.

## Pruebas
```bash
pytest -q
```
Son 52 pruebas: intérprete, riesgo, flujo completo (envío normal, ARGt, duplicado, estafa, límites, deslizamiento, saldo e idempotencia), API, recibo, lógica del bot y fork. Las del fork se omiten si Anvil está apagado. No necesitan API key.

## Estructura
```
app/
  main.py          API FastAPI y página de recibo
  transfers.py     máquina de estados del envío (lo único que ejecuta)
  interpreter.py   frase → pedido estructurado (IA o reglas locales)
  quoter.py        comparador de caminos con Decimal
  risk.py          riesgo y límites, Python puro
  explainer.py     explicación en lenguaje simple
  belo_price.py    cliente de la API pública de precios de Belo
  curve.py         lectura on-chain del pool de Curve
  swaps.py         única fuente de cotización (cotiza y ejecuta con lo mismo)
  llm.py           IA intercambiable: OpenAI, Anthropic o Bedrock
  adapters/        sim y onchain (Twin + Curve)
  telegram_bot.py  bot con botones
  audit.py         bitácora encadenada
  templates/       recibo web
data/              foto de precios y rutas de comparación
reviews/           469 reseñas negativas de Google Play usadas para priorizar
deploy/            Caddyfile y guía de AWS
_archivo_agentico/ código del reto agéntico anterior (archivado)
```

> Prototipo del Hackathon 30X. No constituye asesoría financiera. No usa datos reales de usuarios.
