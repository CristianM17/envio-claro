# Integración con el Agentic Banking MCP de Belo

> **Estado: conector listo, NO probado contra Belo.** No tenemos cuenta developer y los nombres exactos de las
> herramientas del MCP no son públicos. Se probó con un MCP falso (`tests/test_belo_mcp.py`).

## La idea: Envío claro es la capa de confianza sobre los rieles de Belo

Belo ya mueve la plata: cuentas, conversiones, envíos y, desde octubre de 2026, un MCP de banca agéntica con la regla
"el usuario instruye, el agente propone y el humano aprueba" ([iProUP](https://www.iproup.com/finanzas/72121-inteligencia-artificial-bancos-como-acceder-sistema-argentino-automatiza-cuenta)).
Envío claro **no compite con eso: lo complementa**. Antes de enviar agrega el costo total comparado, la revisión anti-estafa
y anti-duplicados explicada en simple, el aviso a quien recibe y un recibo verificable.

Pasar de la demo a Belo cambia **un solo archivo**: `ADAPTER=belo_mcp` en `.env` (más `BELO_MCP_URL` y `BELO_MCP_TOKEN`).
El bot, el cotizador, las reglas de riesgo y el recibo no cambian.

## Cómo se conecta

| Envío claro (`BankingAdapter`) | Herramienta del MCP de Belo (supuesta) | Notas |
|---|---|---|
| `get_balances()` | `get_balance` | Saldo por moneda, en `Decimal` |
| `get_quote()` | `get_quote` | Hoy usamos la API pública `/public/price` |
| `swap()` | `convert` | COLt → USDT0 o USDT0 → ARGt, con `min_amount_out` |
| `transfer()` | `create_transfer` | Lleva `idempotency_key`: reintentar no duplica |
| espera de aprobación | `get_approval_status` | La operación solo se ejecuta si la persona la aprueba en Belo |
| `limits()` | `get_limits` | Los límites de Belo se suman a las reglas de `app/risk.py` |

Los nombres viven en `TOOLS` (`app/adapters/belo_mcp.py`) y se ajustan con la documentación developer.

```mermaid
sequenceDiagram
  actor A as Andrés
  participant EC as Envío claro
  participant MCP as MCP de Belo
  participant BA as App de Belo
  A->>EC: «Mándale 200 mil pesos a mi mamá»
  EC->>EC: interpreta, cotiza, compara y revisa el riesgo
  EC->>A: costo total, cuánto llega, cuándo llega y alertas
  A->>EC: ✅ Confirmar
  EC->>MCP: convert / create_transfer (idempotency_key)
  MCP-->>EC: pendiente de aprobación
  MCP->>BA: pedido de aprobación
  A->>BA: Aprueba
  EC->>MCP: get_approval_status
  MCP-->>EC: aprobado (id de operación)
  EC->>A: seguimiento y recibo verificable
  EC-->>A: aviso a Marta
```

## Garantías
- **Nunca opera sola:** si la persona rechaza la operación en Belo, o se vence el tiempo para aprobarla, el envío se
  detiene y se explica que no se movió plata.
- **Doble confirmación humana:** primero en nuestro chat, con toda la información, y después en Belo.
- **Idempotencia:** cada paso lleva su `idempotency_key`.
- **Sin secretos en el código:** la URL y el token del MCP viven solo en `.env`.

## Qué falta para probarlo de verdad
1. Acceso developer al MCP (lista de espera en agentic.belo.app).
2. Ajustar `TOOLS` y los campos de entrada y salida con la documentación oficial.
3. Correr el flujo de la demo con `ADAPTER=belo_mcp` en una cuenta de prueba.
