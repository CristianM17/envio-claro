# Envío claro · Hackathon 30X (reto Belo "Plata sin fronteras")

- Responder siempre en español. Ahorrar tokens: no releer PDFs ni páginas web; la fuente de verdad es `SPEC.md`.
- Antes de programar, leer solo la sección de `SPEC.md` que haga falta.
- Reglas duras: la IA nunca ejecuta ni decide (interpreta, explica, aporta señales); **la persona confirma cada envío**; los montos van en `Decimal` y wei; `idempotency_key` en cada paso; los secretos solo en `.env`.
- Adaptador por defecto: `ADAPTER=sim`. La demo siempre tiene que poder correr en modo simulado y se declara el modo.
- Red: Arbitrum (42161). Contratos y ABI en `../hackathon-belo-twin-stablecoins.txt`.
- No inventar cifras de competidores: van en `data/competitors.yaml` con fuente, fecha y etiqueta "estimación".
- El reto agéntico quedó archivado en `SPEC_agentico_archivo.md`. El código de políticas, orquestador autónomo y planificador del MVP anterior se reutiliza o se retira según `SPEC.md` §8.
