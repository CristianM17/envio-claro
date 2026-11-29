# Envío claro · Reto Belo "Plata sin fronteras" (Hackathon 30X)

> Documento único de contexto y especificaciones. Fuente de verdad para el equipo y para Claude Code.
> Entrega límite: **martes 1 de diciembre de 2026, 6:00 p. m. (Bogotá)**. Congelar código el martes al mediodía.
> Historia: arrancamos con el reto "Banca agéntica" (archivado en `SPEC_agentico_archivo.md`). Nos pasamos al reto 2 porque no hubo cupo.

---

## 1. El reto (resumen)
Construir una solución para **mover, guardar y usar plata entre países de Latinoamérica de forma más barata, rápida y segura**, también para quien nunca tuvo banco. Sirve a migrantes, freelancers, trabajadores remotos y familias.

- **Ideas del reto que cubrimos:** pagos entre países, seguridad sin fricción y tu primera vez con dólares digitales.
- **Fuera de alcance (decidido):** finanzas para quien no tiene banco (crédito e inversión).
- **Entra:** prototipos funcionales con datos simulados o servicios públicos.
- **No entra:** datos reales de usuarios; evadir controles regulatorios; **agentes que operan solos con la plata de la persona** (es el foco del reto agéntico). En nuestro producto **la persona ejecuta y confirma cada paso**.
- **Entregable:** pitch (3 min), demo (flujo completo desde el punto de vista de la persona) y repositorio público.
- Reto extra **Construye en Público**: publicar avances y mandarlos al grupo de WhatsApp hasta el 1 de diciembre.
- Registrar el **belotag** en Equipos (HackRadar) si hay cuenta en Belo.

| Criterio (1 a 5, el top 10 pasa a la final) | Peso | Qué mostramos |
|---|---|---|
| Impacto en el reto | 30% | Atacamos quejas reales de Belo: envíos que no llegan o se duplican, plata retenida sin aviso, comisiones opacas (§3) |
| Innovación | 20% | IA con intención: entiende el pedido, explica costos y detecta presión de estafa. La decisión es determinista y humana |
| Viabilidad técnica | 20% | Flujo completo de punta a punta, con una transacción real en Arbitrum (hash en el recibo) |
| Viabilidad de implementación | 20% | Usa la API pública de Belo y tokens Twin; arquitectura por adaptadores que Belo puede conectar a su producto |
| Presentación | 10% | Historia de Andrés y su mamá |

---

## 2. Belo: lo que hay que saber
- Fintech argentina. Cuentas, pagos, tarjetas, rendimientos, dólares digitales y cripto en varios países. Lanzó el **Agentic Banking MCP V1.0** en octubre de 2026. Lema: "el usuario instruye, el agente propone y el humano aprueba".
- Según el tutor, el MCP expone: transferencias, consulta de saldo, compra automática, pago de servicios, pagos agendados, pedido de aprobación y límites. Se necesita una **cuenta developer** (proceso de acceso por confirmar). **No dependemos de él**: es una vía futura de integración.
- Fortalezas: comisiones bajas o nulas, cuenta en dólares sin costo, buena conversión.

### Twin Stablecoins (recursos técnicos del hackathon)
- Tokens: ARGt, BRAt, **COLt**, PERt, MEXt, CHLt y BOLt. ERC-20, **18 decimales**, transferencias sin permisos.
- **Trabajamos en Arbitrum (42161)**. ⚠️ La misma dirección es un token distinto según la red: siempre el par (red, dirección).
- **Precio**: `GET https://api.belo.app/public/price` (bid, ask y mid por par). Pública, sin MCP. *Por verificar: qué pares expone.*

| Recurso en Arbitrum | Dirección |
|---|---|
| COLt (token) | `0xa16d5DB80A45157E0e451750B81FF0CC0b61d558` |
| Pool Curve COLt/USDT0 | `0x7d2dffa9e903b8377c96196da424c7965b06bcc3` |
| Vault Morpho COLt Prime | `0x596FD4C6cAb1aeBCe2a847773Ca87F24349D0c56` |
| ARGt (token) | `0x59863989d080B22476DB95656d0C3CC18be92214` |
| Pool Curve ARGt/USDT0 | `0x356d349da9add7efb56a35fab939a2c6d852f853` |

Más contratos y ABI en `../hackathon-belo-twin-stablecoins.txt`. Los tokens de prueba llegan en montos mínimos y hace falta **ETH en Arbitrum para el gas**. Los pools y vaults son de terceros y Twin no genera rendimiento: **no prometemos rendimientos ni liquidez garantizada**.

---

## 3. Dolores reales de los usuarios de Belo
Fuentes: Tu Queja Suma, prensa, un fallo judicial y **469 reseñas negativas de Google Play** (`reviews/`; 399 de Argentina, 70 de Brasil; 247 son de 2026).

| % reseñas | Queja | Qué hace "Envío claro" |
|---|---|---|
| 28% | Transferencias que no llegan o se demoran, cobros dobles, "transferí 10.000 y llegaron 5.000" | **Seguimiento por pasos** con estado real y **guardián de duplicados** (idempotencia) |
| 16% | Soporte que no responde o es un bot | Avisos proactivos y recibo verificable que sirve de evidencia |
| 11% | **Plata retenida hasta 7 días sin avisar** | Muestra desde el inicio **cuánto y cuándo llega** y avisa de cualquier espera |
| 11% | Comisiones opacas (1 USD por enviar USDC, 1% por tarjeta) | **Comparador de costo total** en lenguaje simple |
| 6% | Percepción de "estafa" o "robo" | Bitácora explicada y detección de señales de estafa |
| 19% / 15% | Fallas de la app; validación de identidad | Fuera de alcance |

Cita para el pitch (julio de 2026): *"te pueden retener el dinero por hasta 7 días, y en ningún lado te lo advierten. precisaba ese dinero urgente para mis medicamentos"*.

---

## 4. Competencia
> Formular siempre como "no encontramos evidencia pública de que Belo lo tenga", nunca como "Belo no lo tiene".

- Investigación del reto agéntico (Revolut, Mastercard, Coinbase, Mercado Pago, Lemon, Nuez.app, Belvo): ver `SPEC_agentico_archivo.md` §4.
- ✅ (28 nov) Fuentes en `data/competitors.yaml`: banco (USD 12 por canal virtual, Rankia 2026 / WorldRemit; el margen de cambio no es público) y el promedio de remesas en ALC (5,72% para 200 USD, Q1 2025, Banco Mundial RPW). El exchange se retiró por falta de fuente para esta ruta.

---

## 5. Producto: "Envío claro"
**Persona:** Andrés, 34 años, argentino que vive en Medellín y cobra en pesos colombianos. Cada mes manda plata a su mamá, Marta, en Córdoba, que la prefiere en dólares por la inflación. Hoy paga comisiones que no entiende, no sabe cuándo llega y teme que se pierda.

**Promesa:** "Mandas plata a otro país sabiendo cuánto cuesta, cuánto llega y cuándo llega, y con alguien cuidándote de las estafas."

### Qué es (y qué no)
Es un **producto propio que funciona al lado de Belo**, no una integración dentro de su app. Tiene tres piezas:

| Pieza | Qué es | Para quién |
|---|---|---|
| **Bot de Telegram** | Experiencia principal en chat: pedir, comparar, confirmar, recibir avisos | Andrés |
| **Página web de seguimiento y recibo** | Enlace que manda el bot: línea de tiempo, costo desglosado, recibo verificable | Andrés y evaluadores |
| **Aviso a la receptora** | Mensaje simple por Telegram (otro chat en la demo) | Marta |

Camino a producción para Belo: módulo "Enviar a Argentina" dentro de su app que llama nuestro servicio por API, o bot vinculado; el adaptador se cambia por el de Belo.

### Flujo de la demo (de punta a punta)
1. **Primera vez**: 3 mensajes que explican qué es un dólar digital, sin jerga, con un envío de monto mínimo.
2. **Pedido libre**: "Mándale 200 mil pesos a mi mamá en Argentina". La IA lo convierte en un pedido estructurado.
3. **Comparación**: tabla de caminos (costo total, cuánto recibe Marta, tiempo). Uno se calcula en vivo con la cotización de Belo y el pool de Curve; los demás son estimaciones etiquetadas.
4. **Elección de moneda de la receptora**: dólares digitales (USDT0) o pesos argentinos digitales (ARGt). Por defecto USDT0.
5. **Revisión de riesgo (sin fricción)**: si todo es normal, un clic. Si hay señales, se frena y se explica.
6. **Confirmación humana** con botones. Nada se mueve sin ella.
7. **Ejecución** (Arbitrum o simulada): convertir COLt → USDT0 (Curve) y enviar a la billetera de Marta (o USDT0 → ARGt si eligió pesos).
8. **Seguimiento** por pasos y aviso a Marta.
9. **Recibo verificable** con la bitácora encadenada y el hash de la transacción.

### Escenas de impacto
- **Guardián de duplicados**: Andrés reintenta el mismo envío a los pocos minutos. Se detiene: "Detuve un envío igual al de hace 2 minutos. Si sí era intencional, confírmalo aquí."
- **Anti-estafa sin fricción**: llega un pedido "urgente, no le digas a nadie" hacia un destinatario nuevo. Se frena con una explicación en lenguaje simple y se pide verificar por otra vía.

---

## 6. Requerimientos funcionales
| ID | Requerimiento | Prioridad |
|---|---|---|
| RF1 | Interpretar un pedido en lenguaje natural y convertirlo en un envío estructurado (monto, moneda, destinatario, moneda de llegada) que el usuario confirma | MVP |
| RF2 | Cotizar y **comparar caminos** con costo total, monto que recibe el destinatario y tiempo; cotización en vivo de Belo y del pool | MVP |
| RF3 | **Revisión de riesgo**: duplicado, destinatario nuevo, monto inusual y señales de presión en el mensaje | MVP |
| RF4 | **Confirmación humana** explícita con botones antes de ejecutar | MVP |
| RF5 | Ejecutar mediante un adaptador (`sim` o `onchain`) con idempotencia | MVP |
| RF6 | **Seguimiento por pasos** con estado y hash por paso | MVP |
| RF7 | **Recibo verificable**: bitácora con hashes encadenados y explicación en lenguaje simple | MVP |
| RF8 | Aviso a la receptora con cuánto llegó y cómo usarlo | MVP |
| RF9 | Página web de seguimiento y recibo | MVP |
| RF10 | Onboarding "tu primera vez" con dólares digitales | MVP |
| RF11 | Límites visibles (por envío, por día) como protección del usuario | MVP |
| RF12 | Exportar el recibo (PDF o CSV) | Deseable |
| RF13 | Ruta con swap a ARGt (pesos argentinos) además de USDT0 | Deseable |
| RF14 | Aprobación con PIN o passkey para envíos grandes | Deseable |
| RF15 | Otros corredores (México, Brasil) | Futuro |

## 7. Requerimientos no funcionales
- **La IA nunca ejecuta ni decide.** Interpreta, explica y aporta señales; la decisión de riesgo es una regla determinista y la confirmación es humana.
- **Idempotencia**: cada paso tiene `idempotency_key` única; nunca se ejecuta dos veces.
- **Montos en `Decimal`**, nunca `float`. En cadena: los tokens Twin tienen 18 decimales, pero **USDT0 tiene 6**; siempre se usan los decimales de cada token.
- **Secretos solo en `.env`** (token del bot, API key, clave de la billetera de prueba). Billetera de prueba con fondos mínimos.
- **Solo datos simulados** de personas. No se evaden controles regulatorios.
- **La demo siempre corre en modo `sim`** si la blockchain falla en vivo, y se dice cuál modo se está usando.
- No se prometen rendimientos ni tiempos garantizados; se muestran estimaciones etiquetadas.

---

## 8. Arquitectura

```
 Andrés ──> [Bot Telegram] ─┐
 Andrés ──> [Página web  ] ─┼─> API (FastAPI) ─> Orquestador de envíos (máquina de estados)
 Marta  <── [Aviso Telegram]┘        │                 │
                                      │                 ├─> Intérprete (LLM): pedido -> envío estructurado
                                      │                 ├─> Cotizador / comparador: Belo price + Curve + estimaciones
                                      │                 ├─> Explicador (LLM): costos y recibo en lenguaje simple
                                      │                 ├─> Riesgo (reglas deterministas + señales del LLM)
                                      │                 ├─> Límites (Python puro)
                                      │                 └─> Adaptador ─> SimAdapter | OnchainAdapter (web3.py, Arbitrum)
                                      └─> SQLite / PostgreSQL (envíos, pasos, destinatarios, bitácora)
```

### Stack
- **Backend:** Python 3.12, FastAPI, SQLAlchemy y SQLite (PostgreSQL opcional).
- **Web:** páginas servidas por el mismo FastAPI (plantillas, sin proyecto frontend aparte) para tener un solo despliegue.
- **IA:** proveedor intercambiable (`app/llm.py`): Anthropic, OpenAI o Amazon Bedrock. Hoy se usa OpenAI (modelo pequeño en pruebas y uno mejor en la presentación). La IA nunca decide monto ni moneda de llegada: si lo que lee no coincide con las reglas locales, se le pregunta a la persona. Bedrock quedó bloqueado por el plan de la cuenta de AWS.
- **Blockchain:** `web3.py` y RPC público de Arbitrum.
- **Telegram:** `python-telegram-bot`.
- **Despliegue:** ver §12.

### Contrato del adaptador
```python
class BankingAdapter(Protocol):
    def get_balances(self, wallet: str) -> dict[str, Decimal]: ...
    def get_quote(self, base: str, quote: str) -> Quote: ...
    def transfer(self, token: str, to: str, amount: Decimal, idem_key: str) -> ExecResult: ...
    def swap(self, from_token: str, to_token: str, amount: Decimal, min_out: Decimal, idem_key: str) -> ExecResult: ...
```
`ADAPTER=sim|onchain|belo_mcp` en el `.env`. ✅ (29 nov) El conector `belo_mcp` está listo pero no probado contra Belo (sin acceso developer); se probó con un MCP falso. Ver `docs/BELO_MCP.md`.

### Rutas que compara el cotizador
| Ruta | Cómo se obtiene |
|---|---|
| **Stablecoins Twin** (la nuestra) | En vivo: precio de Belo + `get_dy` del pool de Curve + estimación de gas |
| Banco o giro tradicional | Estimación etiquetada en `data/competitors.yaml` con fuente y fecha |
| Remesadora | Estimación etiquetada |
| Exchange cripto genérico | Estimación etiquetada |

---

## 9. Modelo de datos
```
User(id, name, telegram_chat_id, wallet_address, country)
Recipient(id, user_id, alias, country, telegram_chat_id, wallet_address, verified, first_seen_at)
Transfer(id, user_id, recipient_id, source_token, source_amount, dest_token, dest_amount_est,
         status[draft|quoted|risk_checked|awaiting_confirmation|executing|delivered|blocked|cancelled|failed],
         raw_text, quote_snapshot JSON, risk_level[low|medium|high], risk_reasons JSON,
         confirmed_at, confirmed_via, idempotency_key UNIQUE, public_token, created_at)
TransferStep(id, transfer_id, kind[convert|send|notify], status[pending|done|failed],
             tx_hash, detail, explanation, idempotency_key UNIQUE, ts)
AuditLog(id, user_id, ts, actor[user|assistant|risk|system], event, payload JSON, hash_prev, hash)
```
`hash = sha256(hash_prev + payload)`: la bitácora no se puede alterar sin que se note. Ya implementada.

## 10. Riesgo y límites (deterministas)
| Regla | Parámetro inicial | Efecto |
|---|---|---|
| Duplicado (mismo destinatario y monto) | Menos de 10 min | Se detiene; el usuario puede confirmar si fue intencional |
| Destinatario nuevo | — | Confirmación adicional |
| Monto inusual | Más de 3 veces su mayor envío previo | Confirmación adicional |
| Señales de presión o secreto en el mensaje | Urgencia, "no le digas a nadie", cambio de cuenta | Se detiene y se explica (el LLM solo marca la señal; la regla decide) |
| Límite por envío | 1.000 USD equivalentes | Se bloquea |
| Límite por día | 1.500 USD equivalentes | Se bloquea |
| Deslizamiento del swap | Máximo 1% frente a la cotización | Se cancela |

## 11. API (FastAPI)
| Método | Ruta | Uso |
|---|---|---|
| POST | `/transfers/parse` | Texto libre a envío estructurado (LLM) |
| POST | `/transfers/{id}/quote` | Comparación de caminos |
| POST | `/transfers/{id}/confirm` | Confirma y ejecuta (también desde Telegram) |
| POST | `/transfers/{id}/cancel` | Cancela |
| GET | `/transfers/{id}` | Estado y línea de tiempo |
| GET | `/t/{public_token}` | Página web de seguimiento y recibo |
| GET | `/transfers/{id}/receipt` | Recibo con verificación de la cadena |
| GET | `/audit` · `/audit/export` | Bitácora y exportación |
| GET | `/quote?pair=COP/USDT` | Pasa la cotización de Belo |
| POST | `/simulate/...` | Datos de demo |

---

## 12. Despliegue (decidido: AWS, crédito disponible 142,59 USD)
**Decisión:** una sola instancia en AWS (Lightsail o EC2 pequeña) con Docker Compose y Caddy para HTTPS; SQLite en disco. El crédito sobra para 5 días. IA: Claude por clave directa de Anthropic, o por Amazon Bedrock si el crédito de AWS lo cubre (verificar en Facturación).

Necesita estar encendido 24/7 durante la evaluación: API, bot (escucha botones), base de datos y páginas con HTTPS. Alternativas evaluadas:

| Opción | Pro | Contra |
|---|---|---|
| **VM en Google Cloud + Docker + Caddy (HTTPS)** | Un solo proceso, SQLite en disco, bot siempre vivo, los 300 USD sobran | Algo de administración |
| Cloud Run | Despliegue en un comando | SQLite no persiste: hace falta Cloud SQL; el bot necesita instancia mínima encendida |
| AWS (EC2 o Lightsail) | Equivalente a la VM | Crédito inicial menor (verificar) |
| Railway o Render | Lo más rápido | Plan gratis limitado y puede dormirse |

Por verificar: si el crédito de Google cubre Claude en Vertex AI (si no, clave directa de Anthropic), dominio gratuito para HTTPS.

## 13. Plan de trabajo (28 nov a 1 dic, 6 p. m.)
| Día | Entregable |
|---|---|
| Sáb 28 | SPEC aprobado, despliegue base, intérprete, cotizador, máquina de estados y bot (flujo `sim`) |
| Dom 29 | Riesgo y guardián, página de seguimiento y recibo, onboarding, `OnchainAdapter` (si llegaron tokens y ETH) |
| Lun 30 | Pulido, guion de demo, pitch, **video de respaldo grabado**, publicaciones de Construye en Público |
| Mar 1 | Congelar código al mediodía, ensayo, README con arquitectura y cómo correrlo, entrega |

**Definición de terminado:** la demo corre en `sim` y en `onchain` contra un **fork local de Arbitrum** (decidido el 28 nov: Belo no entrega COLt ni ETH, así que no hay transacción en la red pública; se declara en el pitch y en el recibo); README con arquitectura, cómo correrlo y video de respaldo.

## 14. Guion del pitch (3 minutos)
1. **El problema** (30 s): Andrés y Marta; las quejas reales de Belo (envíos que no llegan, plata retenida sin aviso).
2. **La solución** (20 s): "Sabes cuánto cuesta, cuánto llega y cuándo llega, y alguien te cuida de las estafas."
3. **Demo** (90 s): pedido en una frase, comparación, confirmación, envío en Arbitrum, seguimiento, aviso a Marta, el guardián frena un duplicado.
4. **Por qué sirve a Belo** (30 s): módulo "Enviar a Argentina", usa su API de precios y tokens Twin; menos reclamos con recibo verificable.
5. **Honestidad** (10 s): costos de competidores son estimaciones con fuente; modo de ejecución declarado.

## 15. Decisiones abiertas
- ✅ Verificado el 28 nov: `api.belo.app/public/price` responde 200 con 167 pares (bid, ask, spread). No hay "COP" como código; el peso colombiano es **COLt**. Existen `USDT/COLt`, `COLt/ARGt`, `COLt/ARS`, `USDT/ARS`, `USDT/ARGt`, `USD_AR/ARS`. Cubre el corredor.
- Cómo conseguir COLt y ETH de gas en Arbitrum: el material dice "podés obtener tokens via belo"; confirmar con mentores el mecanismo exacto.
- ✅ Medido el 28 nov en el pool real COLt/USDT0 (Arbitrum, lectura `get_dy`): profundidad ≈ 1.137 USDT0 y comisión ≈ 0,3%. 200.000 COLt → 57,45 USDT0 (costo ≈ 0,08% frente al precio medio de Belo); 1 millón de COLt pierde ≈ 3,5%; 2 millones, ≈ 9,4%. Sirve para envíos pequeños; el comparador muestra el impacto de precio real.
- Llegada de tokens de prueba y ETH para el gas.
- Fuentes públicas de costos de la competencia.
- Nube y proveedor de IA (clave directa o Vertex).
- Reasignación al reto 2 en HackRadar y belotag en Equipos.

## 16. Fuentes
- Retos: `../reto 2.pdf` (este) y `../reto 1.pdf` (archivado). Twin: `../hackathon-belo-twin-stablecoins.txt`. Diapositivas de Belo: `../integraciones 1.png`, `../integraciones 2.png`
- Quejas: tuquejasuma.com/belo · iproup.com · elmonterizo.com · reseñas en `reviews/`
- Competencia y banca agéntica: ver `SPEC_agentico_archivo.md` §14.
