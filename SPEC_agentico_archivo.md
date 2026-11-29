# Agente Freelancer · Reto Belo "Banca agéntica" (Hackathon 30X)

> Documento único de contexto y especificaciones. Fuente de verdad para el equipo y para Claude Code.
> Entrega límite: **martes 1 de diciembre de 2026, 6:00 p. m. (Bogotá)**. Plan B: reto "Plata sin fronteras" (ver §11).

---

## 1. El reto (resumen)
Construir un agente de IA que **paga, ahorra o invierte por la persona**. Debe cumplir tres cosas obligatorias:

| Obligatorio | Cómo lo cumplimos |
|---|---|
| **Reglas claras**: límites, permisos y presupuesto | Motor de políticas determinista (no lo decide la IA), configurable por el usuario |
| **Control humano**: las operaciones importantes se aprueban antes | Aprobación por Telegram (o WhatsApp) con botones Aprobar/Rechazar |
| **Transparencia**: qué hizo, por qué y con cuánta plata | Bitácora auditable + explicación en lenguaje simple de cada movimiento |

**No entra:** agentes sin límites ni aprobación, ni datos reales de usuarios.
**Entregable:** pitch, demo y **repositorio público**. La demo debe mostrar **al menos una operación de punta a punta** con sus reglas y su explicación.

**Evaluación (escala de 1 a 5, el top 10 pasa a la final):**
| Criterio | Peso | Qué mostramos |
|---|---|---|
| Impacto en el reto | 30% | Ataca los dolores reales de los usuarios de Belo (§3) y el lema "el usuario instruye, el agente propone, el humano aprueba" |
| Innovación | 20% | La IA interpreta instrucciones, propone planes y explica; la política es determinista. El guardián detecta anomalías |
| Viabilidad técnica | 20% | Operación real en Arbitrum con tokens Twin, más un adaptador MCP listo |
| Viabilidad de implementación | 20% | Arquitectura por adaptadores: Belo lo conecta a su MCP cambiando una línea |
| Presentación | 10% | Historia de una freelancer colombiana, de punta a punta |

Reto extra **Construye en Público**: publicar avances en redes y mandarlos al grupo de WhatsApp hasta el 1 de diciembre.

---

## 2. Belo: lo que hay que saber
- Fintech argentina. Ofrece cuentas, pagos, tarjetas, rendimientos, dólares digitales y cripto en varios países de la región. Lanzó el **Agentic Banking MCP V1.0** en octubre de 2026.
- Lema: **"el usuario instruye, el agente propone y el humano aprueba"**. Para el CEO (Manuel Beaudroit), la banca clásica trata todo comportamiento no humano como fraude.
- **Belo Agentic Banking OS**: agentes y humanos usan los mismos productos.
  - Acceso: APIs, MCPs, plug-ins, conectores, mercado de LLM y "tamagotchis".
  - Productos: cuentas y pagos, tarjetas y suscripciones, rendimientos y créditos, stablecoins y cripto, manejo de activos y tesorería.
- Modelo de ingresos: cobro por uso de API y MCP; comisiones de pagos (cobros, pagos y entre países); tarjetas (emisión, intercambio y cambio de moneda); créditos (originación e intereses); tesorería (spread y rendimiento); manejo de activos; planes empresariales.
  → **Nuestro agente genera ingresos en varias de esas líneas: uso de MCP, pagos, cambio de moneda y tesorería.** Eso va en el pitch (viabilidad de implementación).
- Fortalezas: comisiones bajas o nulas, cuenta en dólares sin costo, buena conversión, fácil de usar.

### Twin Stablecoins (recursos técnicos del hackathon)
- Tokens: ARGt, BRAt, **COLt**, PERt, MEXt, CHLt y BOLt. ERC-20 Upgradeable (OpenZeppelin, beacon proxy), **18 decimales**, transferencias sin permisos.
- Redes: Arbitrum, Base, Polygon, Ethereum y Avalanche. **Trabajamos en Arbitrum (42161)**, que es donde están los pools y los vaults.
- ⚠️ La misma dirección es un token distinto según la red. Siempre se usa el par (red, dirección).
- **Precio**: `GET https://api.belo.app/public/price` (bid, ask y mid por par). Pública, sin MCP.
- Logos: `https://assets.twin.finance/media/tokens/32x32/<TICKER>.svg`

| Recurso en Arbitrum | Dirección |
|---|---|
| COLt (token) | `0xa16d5DB80A45157E0e451750B81FF0CC0b61d558` |
| Pool Curve COLt/USDT0 | `0x7d2dffa9e903b8377c96196da424c7965b06bcc3` |
| Vault Morpho COLt Prime | `0x596FD4C6cAb1aeBCe2a847773Ca87F24349D0c56` |
| ARGt (token) | `0x59863989d080B22476DB95656d0C3CC18be92214` |
| Pool Curve ARGt/USDT0 | `0x356d349da9add7efb56a35fab939a2c6d852f853` |

El resto de contratos y la ABI del bridge están en `../hackathon-belo-twin-stablecoins.txt`.
- Bridge LayerZero V2 (OFT): por ahora **solo ARGt**. No lo necesitamos en el MVP.
- Los tokens de prueba se entregan en montos mínimos. Hace falta **ETH en Arbitrum para el gas**.
- Aviso legal: los pools y vaults son de terceros, y Twin no genera rendimiento. **En la app y en el pitch no prometemos rendimientos garantizados.**

---

## 3. Dolores reales de los usuarios de Belo
Vienen de Tu Queja Suma, de la prensa y de un fallo judicial. Hay que completarlos con las reseñas de Google Play: ver `reviews/`.

| # | Queja | Evidencia | Funcionalidad que la ataca |
|---|---|---|---|
| D1 | Cuentas pausadas o bloqueadas sin explicación (la principal) | Bloqueos de hasta 8 meses por "comportamiento sospechoso"; solo el **18%** de los reclamos se resuelve | **Bitácora explicada**: cada movimiento tiene un "por qué" y una regla de origen. Sirve como evidencia ante el área de cumplimiento |
| D2 | Fondos retenidos | No pueden retirar mientras la cuenta está pausada | Reglas y límites visibles, y un historial exportable |
| D3 | Soporte lento o automático (~12 h) | Reclamos | **Avisos proactivos**: el agente avisa antes de que el usuario tenga que preguntar |
| D4 | Pix o transferencias no acreditadas; duplicadas o triplicadas tras una actualización | iProUP, reclamos | **Guardián**: detecta duplicados y pagos sin confirmar, y bloquea la segunda ejecución (idempotencia) |
| D5 | Validación de identidad o correos que no llegan | Fallo judicial en Tucumán ($7,7 millones) | Fuera del alcance; sirve como contexto para el pitch |
| D6 | Miedo a perder la plata (episodio "corralito") | Prensa | **El humano aprueba**; nada grande se mueve sin su confirmación |

### Google Play: 469 reseñas negativas (1 y 2 estrellas, `com.belo.android`, puntaje general 4,58)
Archivos: `reviews/resenas_negativas.csv` y `.txt`. 399 son de Argentina y 70 de Brasil. **247 son de 2026**: el problema va en aumento.

| % | Queja | Funcionalidad |
|---|---|---|
| 28% | **Transferencias o Pix que no llegan o se demoran**; cobros dobles; "transferí 10.000 y llegaron 5.000" | Guardián (D4) y **seguimiento del estado de cada pago** |
| 19% | Fallas de la app, mantenimiento, cierres de sesión constantes | Fuera del alcance |
| 16% | Soporte que no responde o es un bot | Avisos proactivos (D3) |
| 15% | Validación de identidad que se repite o se cuelga | Fuera del alcance |
| 11% | **Plata retenida**: desde 2026 retienen los ingresos **hasta 7 días sin avisar** (cuentas nuevas, cobros en otra moneda, "límite de movimientos") | **D7 (nuevo)**: el agente **avisa antes** y planea con la plata disponible, no con la retenida |
| 11% | Comisiones: 1% por compra con tarjeta; 1 USD por enviar USDC (Binance cobra 0,12) | El agente **compara el costo** antes de mover plata y lo explica |
| 6% | "Estafa" o "robo" (percepción) | Bitácora explicada (D1) |

Cita para el pitch (201 me gusta): reseña de 2 estrellas de enero de 2025, que habla de cierres de la app desde el registro. Cita más fuerte: *"te pueden retener el dinero por hasta 7 días, y en ningún lado te lo advierten. precisaba ese dinero urgente para mis medicamentos"* (julio de 2026).

---

## 4. Competencia: qué hacen otros que Belo (públicamente) no
> Formularlo siempre como "no encontramos evidencia pública de que Belo lo tenga", nunca como "Belo no lo tiene".

| Jugador | Qué hace | Diferencia que podemos implementar |
|---|---|---|
| **Revolut** | Revolut Pay compatible con **AP2 (Agent Payments Protocol de Google)**; programa Visa Agentic Ready; compra de un agente autenticada con **passkey** | Aprobación con **autenticación fuerte** (passkey o PIN) en el paso humano |
| **Mastercard Agent Pay** | "Agent Credentials": credenciales propias para el agente y **límites de gasto** por agente | **Identidad propia del agente** con su propio presupuesto, separada de la del usuario |
| **Coinbase Agentic Wallets** (feb 2026) | **Topes de gasto por sesión** | **Presupuesto por sesión o por tarea**, además del mensual |
| **Mercado Pago / Mercado Libre** | El caso más avanzado de compras agénticas en la región; compra dentro de ChatGPT | **El agente se usa desde el chat** (Telegram), no solo desde la app |
| **Lemon** (4,5 millones de usuarios, US$14,5 millones de Tether) | Explora **MCP** y crédito; "2027 será el año de los agentes" | Es la amenaza directa: llegar primero con un caso de uso concreto |
| **Belvo MCP** | 3 servidores MCP de open finance: datos de **otros bancos** | **Vista multibanco**: el agente ve ingresos que llegan a otras cuentas (simulado) |
| **Nuez.app** | "Primer neobanco agéntico argentino" | Competidor directo en el relato; diferenciarnos con cumplimiento y explicabilidad |
| Riesgo señalado por el FMI | Trazabilidad de la autorización y responsabilidad sin resolver | **Bitácora firmada**: quién instruyó, qué propuso el agente, quién aprobó y qué regla aplicó |

**Frase para el pitch:** "Revolut y Mastercard ya dan límites y credenciales a los agentes. Nosotros le damos a Belo eso más algo que nadie tiene: **un agente que explica cada peso que mueve**, para que ni el usuario ni el área de cumplimiento tengan que adivinar."

---

## 5. Producto: "Agente Freelancer"
**Persona:** Laura, 29 años, diseñadora en Medellín. Cobra en USD a clientes de EE. UU. y gasta en COP. Hoy pierde plata en la conversión, se le olvida apartar lo de impuestos y paga tarde el arriendo.

**Promesa:** "Te llega un pago y el agente lo reparte como tú dijiste: impuestos, gastos fijos y ahorro. Te pide permiso cuando toca y te explica todo."

### Flujo principal de la demo (de punta a punta)
1. Llegan **500 USDT0** a la billetera de Laura (simulado o real).
2. El **agente** detecta el ingreso, lee las reglas y **propone un plan**:
   - Apartar el 15% para impuestos (75 USDT0) en la "bóveda de impuestos".
   - Convertir 300 USDT0 a COLt en el pool de Curve, con la cotización de la API de Belo.
   - Pagar el arriendo (≈ 1.200.000 COP en COLt) al arrendador. **Pasa del límite automático, así que pide aprobación.**
   - Dejar el resto como ahorro.
3. El **motor de políticas** revisa cada paso: monto, destinatario permitido, presupuesto, horario y posibles duplicados.
4. Por **Telegram**, Laura recibe: "Te llegaron 500 USD. Propongo: … ¿Apruebas el pago del arriendo de 1,2 millones a Juan (arrendador)?" con los botones **[Aprobar] [Rechazar]**.
5. Se **ejecuta** (en la blockchain o simulado). Se guarda el hash de la transacción.
6. **Explicación** final: "Moví 300 USD a pesos digitales a 4.010 COP por dólar, porque tu regla dice que tus gastos fijos son en pesos. Pagué el arriendo con tu aprobación de las 3:42 p. m. Aparté 75 USD de impuestos (15%, tu regla). Quedan 125 USD de ahorro."
7. En el **tablero** se ven las reglas, la bitácora, los saldos por "bolsillo" y la próxima acción.

### Escena de impacto (guardián, D4)
Llega un segundo "pago de arriendo" idéntico a los 2 minutos. El guardián lo **bloquea** como duplicado y avisa: "Detuve un pago repetido igual al de hace 2 minutos. Si sí era intencional, apruébalo aquí."

---

## 6. Requerimientos funcionales
| ID | Requerimiento | Prioridad |
|---|---|---|
| RF1 | El usuario define reglas en lenguaje natural ("aparta 15% para impuestos") y la IA las convierte en una **regla estructurada** (JSON), que el usuario confirma | MVP |
| RF2 | Detectar ingresos en la billetera (sondeo del saldo o eventos `Transfer`) | MVP |
| RF3 | La IA genera un **plan** (lista de acciones) a partir del ingreso y las reglas | MVP |
| RF4 | El **motor de políticas** valida cada acción: límite por operación, presupuesto mensual, tope por sesión, lista de destinatarios permitidos, horario y deduplicación | MVP |
| RF5 | Las acciones que superan el umbral se **aprueban** por Telegram; las que no, se ejecutan solas | MVP |
| RF6 | Ejecutar las acciones mediante un **adaptador** (simulado, blockchain o MCP de Belo) | MVP |
| RF7 | Una **bitácora** guarda instrucción, plan, decisión de la política, aprobación, ejecución (hash) y explicación | MVP |
| RF8 | **Explicación** en lenguaje simple de cada operación y resumen del lote | MVP |
| RF9 | **Tablero** web con reglas, bitácora, bolsillos y aprobaciones pendientes | MVP |
| RF10 | **Guardián**: duplicados, montos raros y destinatarios nuevos, con bloqueo y alerta | MVP |
| RF11 | Cotización en vivo con `api.belo.app/public/price` | MVP |
| RF12 | Swap USDT0 → COLt en Curve (en la blockchain) | Deseable |
| RF13 | Depósito de ahorro en el vault Morpho COLt Prime | Deseable |
| RF14 | Aprobación con PIN o passkey | Deseable |
| RF15 | Instrucciones por chat: "¿cuánto llevo de impuestos?" o "paga la luz" | Deseable |
| RF16 | Exportar la bitácora (PDF o CSV) como evidencia ante cumplimiento (D1) | Deseable |

## 7. Requerimientos no funcionales
- **La IA nunca ejecuta directamente.** Solo propone; la política y el humano deciden. Las claves privadas jamás pasan por el LLM.
- **Idempotencia**: cada acción tiene una `idempotency_key`; nunca se ejecuta dos veces.
- Secretos en `.env` (nunca en el repositorio público): clave privada de la billetera de prueba, token del bot y API key.
- Solo datos simulados de usuarios.
- Montos en enteros con 18 decimales (`Decimal` y wei), nunca `float`.
- Todo se tiene que poder demostrar en **modo simulado** si la blockchain o el MCP fallan en vivo.

---

## 8. Arquitectura
```
[Telegram bot] ─┐                         ┌─> SimAdapter      (demo segura)
[Tablero web] ──┼─> API (FastAPI) ─> Orquestador ─┼─> OnchainAdapter  (web3.py, Arbitrum)
                │        │               │        └─> BeloMCPAdapter  (cuando den acceso)
                │        │               ├─> Agente LLM (Claude): interpreta, planea, explica
                │        │               ├─> Motor de políticas (Python puro, determinista)
                │        │               └─> Guardián (reglas de anomalías)
                │        └─> PostgreSQL / SQLite (reglas, planes, acciones, bitácora)
                └─ Monitor de ingresos (sondeo cada 15 s)
```

### Stack
- **Backend**: Python 3.12, FastAPI, SQLAlchemy y SQLite (PostgreSQL opcional), APScheduler para el monitor.
- **IA**: API de Claude con uso de herramientas (tool use). Modelo `claude-sonnet-5-5` para planear y `claude-haiku-5-5` para explicar (más barato).
- **Blockchain**: `web3.py` y RPC público de Arbitrum. ABI ERC-20 estándar, ABI del pool Curve (`exchange`, `get_dy`) y ABI ERC-4626 para Morpho (`deposit`).
- **Aprobaciones**: `python-telegram-bot` (gratis e inmediato; la API de WhatsApp Business tarda en aprobarse).
- **Frontend**: Next.js o React con Tailwind si hay alguien de frontend; si no, **Streamlit** (rápido).
- **Despliegue**: Railway, Render o una EC2. Repositorio público en GitHub.

### Interfaz de adaptadores (contrato clave)
```python
class BankingAdapter(Protocol):
    def get_balances(self, wallet: str) -> dict[str, Decimal]: ...
    def get_quote(self, base: str, quote: str) -> Quote: ...          # api.belo.app/public/price
    def transfer(self, token: str, to: str, amount: Decimal, idem_key: str) -> ExecResult: ...
    def swap(self, from_token: str, to_token: str, amount: Decimal, min_out: Decimal, idem_key: str) -> ExecResult: ...
    def deposit_savings(self, token: str, amount: Decimal, idem_key: str) -> ExecResult: ...
```
Se elige con `ADAPTER=sim|onchain|belo_mcp` en el `.env`. **Lo que le vendemos a Belo: cambiar una variable y el agente corre sobre su MCP.**

### Herramientas que ve el LLM (tool use)
`get_balances`, `get_quote`, `get_rules`, `propose_plan(actions[])`, `explain(action_id)`.
El LLM **no** tiene herramientas de ejecución. La ejecución la dispara el orquestador después de la política y de la aprobación.

---

## 9. Modelo de datos
```
User(id, name, telegram_chat_id, wallet_address, pin_hash)
Rule(id, user_id, kind[split_percent|fixed_payment|limit|allowlist|schedule], params JSON, source_text, active, created_at)
Budget(id, user_id, period[month|session], limit_amount, token, spent)
Payee(id, user_id, alias, address, allowlisted bool)
Pocket(id, user_id, name[impuestos|fijos|ahorro], token, balance)
IncomeEvent(id, user_id, token, amount, tx_hash, detected_at)
Plan(id, user_id, income_event_id, llm_reasoning, status, created_at)
Action(id, plan_id, type[transfer|swap|deposit|allocate], params JSON, amount, token,
       policy_decision[auto|needs_approval|blocked], policy_reasons JSON,
       approval_status[pending|approved|rejected|n/a], approved_at, approved_via,
       exec_status, tx_hash, idempotency_key UNIQUE, explanation)
AuditLog(id, user_id, ts, actor[user|agent|policy|guardian|system], event, payload JSON, hash_prev, hash)
```
`AuditLog` encadena hashes (`hash = sha256(hash_prev + payload)`) para que la bitácora no se pueda alterar sin que se note. Es el argumento ante el FMI y ante cumplimiento.

### Reglas del motor de políticas (iniciales)
| Regla | Parámetro por defecto | Efecto |
|---|---|---|
| Límite automático por operación | 100 USD | Si lo supera, pide aprobación |
| Tope por operación | 1.000 USD | Si lo supera, se bloquea |
| Presupuesto mensual del agente | 1.500 USD | Si se pasa, se bloquea y avisa |
| Tope por sesión o lote | 600 USD | Si lo supera, pide aprobación |
| Destinatario fuera de la lista permitida | — | Siempre pide aprobación |
| Duplicado (mismo destino y monto en menos de 10 min) | — | Se bloquea y avisa (guardián) |
| Horario | 7 a. m. a 10 p. m. | Fuera de ese horario, se pone en cola |
| Deslizamiento del swap | Máximo 1% contra la cotización de Belo | Si lo supera, se cancela el swap |

---

## 10. API (FastAPI)
| Método | Ruta | Uso |
|---|---|---|
| POST | `/rules/parse` | Convierte texto en una regla propuesta (LLM) |
| POST | `/rules` | Confirma y guarda la regla |
| GET | `/rules` | Lista las reglas |
| POST | `/simulate/income` | Inyecta un ingreso (demo) |
| GET | `/plans/{id}` | Muestra el plan con sus acciones y decisiones |
| POST | `/actions/{id}/approve` | Aprueba (también desde Telegram) |
| POST | `/actions/{id}/reject` | Rechaza |
| GET | `/audit` | Bitácora |
| GET | `/audit/export` | Exportar CSV o PDF |
| GET | `/pockets` | Saldos por bolsillo |
| GET | `/quote?pair=USDT/COP` | Pasa la cotización de Belo |

---

## 11. Plan B: "Plata sin fronteras"
Si no hay MCP **y** la blockchain falla, se reutiliza el 80% del sistema: cotizador, guardián, bitácora y Telegram. Se reenfoca en **remesas Colombia ↔ Argentina, Brasil o México** con stablecoins Twin. Aquí no hay agente autónomo: el usuario ejecuta cada paso. El guardián pasa a ser "**seguridad sin fricción**" (detección de estafas en el momento).

---

## 12. Plan de trabajo (del 27 de noviembre al 1 de diciembre a las 6 p. m.)
| Bloque | Entregable | Responsable |
|---|---|---|
| Día 1 | Repositorio, modelos, `SimAdapter`, motor de políticas con tests, bot de Telegram con aprobar y rechazar | Backend |
| Día 2 | Orquestador, agente LLM (parsear reglas y planear), explicaciones, bitácora encadenada, guardián | Backend |
| Día 2 | Tablero: reglas, bitácora, bolsillos y pendientes | Frontend |
| Día 3 | `OnchainAdapter` (transfer de COLt en Arbitrum; swap en Curve si alcanza) y adaptador MCP si llega el acceso | Backend |
| Día 3 | Guion de la demo, pitch y video de respaldo de la demo grabado | Producto o pitch |
| Martes | Congelar código al mediodía, ensayo, README y entrega | Todos |

**Definición de terminado:** la demo corre en modo `sim` y en modo `onchain`, con al menos 1 transacción real en Arbitrum y su hash en la bitácora. El README tiene la arquitectura, cómo correrlo y el video de respaldo.

## 13. Guion del pitch (3 minutos)
1. **El problema** (30 s): Laura, freelancer, y las quejas reales de Belo ("me congelaron la cuenta y nadie me explica").
2. **La solución** (20 s): "El usuario instruye, el agente propone, el humano aprueba… **y explica**."
3. **Demo** (90 s): llega el pago → plan → aprobación en Telegram → transacción en Arbitrum → explicación → el guardián bloquea un duplicado.
4. **Por qué gana Belo** (30 s): ingresos por MCP, pagos y cambio de moneda; cambiar una línea lo conecta a su MCP; la bitácora reduce los bloqueos y los reclamos.
5. **Frente a la competencia** (10 s): Revolut y Mastercard dan límites; nosotros damos límites **más** explicación.

## 14. Fuentes
- Retos: `../reto 1.pdf`, `../reto 2.pdf`. Twin: `../hackathon-belo-twin-stablecoins.txt`. Diapositivas de Belo: `../integraciones 1.png`, `../integraciones 2.png`
- Quejas: tuquejasuma.com/belo · iproup.com (fallas y "corralito") · elmonterizo.com (fallo judicial en Tucumán)
- Belo y su banca agéntica: descubre.vc (7 y 8 de octubre de 2026) · iproup.com/finanzas/72121
- Competencia: lanacion.com.ar (Lemon y Tether, nov. 2026) · ecosistemastartup.com (Lemon, Nuez.app, Belvo) · whitesight.net (Revolut AP2, Mastercard Agent Pay) · privacy.com (Coinbase Agentic Wallets) · iproup.com/finanzas/70397 (Mercado Pago agéntico) · FMI, nota sobre IA agéntica y pagos (2026)
