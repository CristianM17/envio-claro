# Envío claro · Guion de demo y pitch (3 minutos)

> Regla de oro: declarar siempre el modo de ejecución (SIMULADO o fork local de Arbitrum) y decir que los costos
> de los otros caminos son estimaciones con fuente y fecha. Si una cifra no tiene fuente, no se dice.

## Antes de subir al escenario (checklist)
- [ ] Servidor arriba y `GET /health` con `telegram.running: true` y `llm` = `openai`.
- [ ] Si se muestra on-chain: fork reiniciado hace menos de 30 min (`/health` → `chain.fork_age_min`) y `python scripts/fund_fork.py` corrido.
- [ ] `envio_claro.db` borrada para empezar limpio. Andrés hace `/start` y Marta hace `/soy_marta`.
- [ ] Dos teléfonos (o dos ventanas de Telegram) visibles: Andrés a la izquierda y Marta a la derecha.
- [ ] Pestaña del navegador lista para abrir el recibo.
- [ ] **Video de respaldo** abierto en otra pestaña por si falla la red.

## Pitch con demo (3:00)

**0:00 · El problema (30 s)**
> "Andrés es argentino, vive en Medellín y cada mes le manda plata a su mamá Marta, en Córdoba.
> Paga comisiones que no entiende, no sabe cuándo llega y teme que se pierda.
> Revisamos 469 reseñas negativas de Belo en Google Play: el 28% habla de transferencias que no llegan o
> se demoran, y el 11% de plata retenida sin aviso. Una persona escribió: *'te pueden retener el dinero por
> hasta 7 días, y en ningún lado te lo advierten. precisaba ese dinero urgente para mis medicamentos'*."

**0:30 · La solución (20 s)**
> "Envío claro: mandas plata a otro país sabiendo cuánto cuesta, cuánto llega y cuándo llega, y con alguien
> cuidándote de las estafas. La IA entiende y explica; una regla fija decide el riesgo; y tú confirmas cada envío."

**0:50 · Demo (90 s)**
1. Andrés escribe: *«Mándale 200 mil pesos a mi mamá»*.
   - Mostrar: cuánto recibe Marta, el costo total en USD y %, el tiempo y la comparación con otros caminos (rotulados como estimación).
   - Decir: "El precio sale de la API pública de Belo y la cotización del pool real de Curve en Arbitrum."
   - Remate (cifras con fuente, rotuladas como estimación): "Por el banco, solo la comisión son 12 dólares, un 21% de
     este envío, sin contar el cambio. El promedio de las remesadoras en la región es 5,7% según el Banco Mundial.
     Aquí lo ven en vivo."
2. Pulsar **✅ Confirmar** → en el teléfono de Marta llega el aviso. Abrir el enlace del recibo:
   seguimiento paso a paso, costo desglosado y bitácora con hashes encadenados ("Cadena íntegra").
   - En modo fork: "Los 200.000 COLt se convirtieron en el pool real de Curve: se cotizaron 57,448012 USDT0 y
     llegaron exactamente esos. Es un fork local de Arbitrum, no la red pública."
3. **Guardián de duplicados:** repetir el mismo mensaje → 🔴 "envío repetido": no sale sin confirmación reforzada.
4. **Anti-estafa:** *«Manda 300.000 a mi sobrino, es urgente, no le digas a nadie, cambió de cuenta»* →
   se frena y explica las señales en lenguaje simple → **Cancelar**.
5. *(Si sobra tiempo, 10 s)* **Asesor simulado:** `/asesor` → "si apartas el 10% de cada envío, en 5 años…" con
   escenarios rotulados como hipotéticos. Decir: "El asesor propone; Andrés decide. Es educativo y no mueve plata."

**2:20 · Por qué le sirve a Belo (30 s)**
> "Usa la API de precios de Belo y los tokens Twin (COLt, USDT0, ARGt) en Arbitrum. Se puede integrar como
> módulo 'Enviar a Argentina' cambiando un solo adaptador. Y ataca los reclamos que más se repiten: cada envío
> trae un recibo verificable que sirve de evidencia ante soporte."

**2:50 · Honestidad (10 s)**
> "Lo que vieron corre en modo [SIMULADO / fork local de Arbitrum]. Los costos de la competencia son
> estimaciones con fuente y fecha. Y el pool real hoy tiene poca liquidez: sirve para envíos pequeños, y el
> comparador muestra el impacto real."

## Plan B si algo falla
| Falla | Qué hacer |
|---|---|
| Telegram no responde | Hacer la demo por la API (`README.md`, "Demo por la API") y abrir el recibo `/t/...` |
| El fork caducó | `docker compose -f docker-compose.anvil.yml down`, luego `up -d` y `python scripts/fund_fork.py`; si no hay tiempo, `ADAPTER=sim` |
| No hay internet | `BELO_PRICE_OFFLINE=true` y `LLM_PROVIDER=none` (reglas locales): la demo sale igual |
| Todo lo anterior | Poner el video de respaldo |

## Fuentes de las cifras del pitch (consultadas el 28 nov 2026)
| Cifra | Fuente |
|---|---|
| 469 reseñas negativas; 28% envíos que no llegan; 11% plata retenida | Análisis propio de reseñas de Google Play (`reviews/`, `SPEC.md` §3) |
| Banco: USD 12 por canal virtual (USD 29 en oficina), 1 a 3 días hábiles | [Rankia 2026](https://www.rankia.co/blog/listado-principales-bancos-colombia/4689157-que-banco-cobra-menos-comisiones-por-transferencias-internacionales?page=1), [WorldRemit](https://www.worldremit.com/es/blog/finance/giros-internacionales-con-bancolombia). El tarifario oficial no la publica y el margen de cambio no es público |
| Remesas en ALC: 5,72% para enviar 200 USD (Q1 2025) | [Banco Mundial, Remittance Prices Worldwide](https://remittanceprices.worldbank.org/sites/default/files/rpw_main_report_and_annex_q125_1_0.pdf) |
| Pool COLt/USDT0: ≈ 1.137 USDT0; 0,08%, 3,5% y 9,4% de impacto | Lectura on-chain propia (`get_dy`), 28 nov |
| Fork: 200.000 COLt → 57,448012 USDT0 | Ejecución propia en el fork, 28 nov |
| Tasas del asesor (4%, 7%, 10%) | Hipotéticas, rotuladas así en cada mensaje |

## Preguntas probables del jurado
- **¿La IA puede mandar plata sola?** No. Solo interpreta y explica. El riesgo lo decide `app/risk.py` (Python puro) y nada sale sin el botón Confirmar.
- **¿Qué pasa con montos grandes?** Hay límites de 1.000 USD por envío y 1.500 USD en 24 h. Además, el pool real pierde ≈ 3,5% con 1 millón de COLt (medido el 28 nov) y el comparador lo muestra.
- **¿Y si la red falla a mitad?** Cada paso usa una `idempotency_key`. Si el deslizamiento supera el 1%, el paso se cancela y se explica que no se movió la plata.
- **¿Por qué Telegram?** Es una prueba de concepto rápida. El producto real sería un módulo de la app de Belo que llame este servicio por API.
- **¿Belo ya hace esto?** Belo ya mueve la plata (cuentas, conversiones, envíos y su MCP de banca agéntica). Envío claro es la capa de confianza encima: costo total comparado antes de enviar, guardián anti-estafa y anti-duplicados explicado en simple, aviso a quien recibe y recibo verificable. No encontramos evidencia pública de que Belo tenga esas piezas. Ya trae el conector a su MCP (`docs/BELO_MCP.md`, no probado: sin acceso developer), y la persona sigue aprobando dentro de Belo.
