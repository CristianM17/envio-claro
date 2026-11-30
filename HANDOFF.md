# Traspaso de sesión: Envío claro (Hackathon 30X, reto 2 "Plata sin fronteras")

> Archivo para continuar en una sesión nueva de Claude Code. No contiene secretos.

## Reglas de trabajo
- Responde siempre en español y ahorra tokens: no releas PDFs ni imágenes.
- La fuente de verdad es `SPEC.md`. Las reglas del proyecto están en `CLAUDE.md`.
- Montos siempre en Decimal, nunca float. Una `idempotency_key` única por acción.
- Secretos solo en `.env`. Nunca imprimas sus valores.
- La IA interpreta y explica, una regla determinista decide el riesgo y la persona confirma cada envío. La IA nunca ejecuta ni decide el monto o la moneda.
- No se gasta dinero propio del usuario: el modo es simulado o un fork local. No hay datos reales de usuarios.
- No inventes cifras de competidores: cada una necesita fuente y fecha, y si no las tiene se marca como "estimación".
- La demo siempre debe poder correr con `ADAPTER=sim`.

## El producto
"Envío claro" es un envío de dinero de Colombia a Argentina. Andrés, en Medellín, le manda a su mamá Marta, en Córdoba. Tiene tres partes:
- **Bot de Telegram**: es la experiencia principal. Muestra la comparación de costos, la revisión de seguridad y la confirmación.
- **Página web**: el recibo y el seguimiento, en `/t/{token}`.
- **Aviso a Marta** por Telegram cuando llega el dinero.

Las fuentes de datos son las siguientes:
- **Precios**: la API pública de Belo, con caché de 60 s y una foto de respaldo en `data/price_snapshot.json`.
- **Cotización**: se lee del pool real de Curve COLt/USDT0 en Arbitrum.
- **Ejecución**: en modo `sim`, o en modo `onchain` contra un fork de Anvil dentro de Docker. El fork usa la clave de prueba de Anvil, que solo es válida en el fork.

## Estado actual
- **Carpeta del proyecto:** `C:\Users\CAMILO.MARIN\Downloads\30x\envio-claro`. Es una copia renombrada y tiene su propio `.venv`.
  - La carpeta vieja `agente-belo` ya se borró (28 nov).
  - Repo en GitHub: `CristianM17/envio-claro` (rama main).
- **Stack:** FastAPI, SQLAlchemy con SQLite, Jinja2, python-telegram-bot (polling), web3 y una capa de LLM intercambiable (`app/llm.py`: openai, anthropic, bedrock o none).
- **Tests:** pasan los 57 con `pytest`. Los 4 del fork se omiten si Anvil está apagado.
- **Paso on-chain verificado en el fork:** se enviaron 200.000 COLt, se cotizaron 57,448012 USDT0 y llegaron exactamente esos.
  - El fork "caduca" porque el RPC público no es de archivo. Para reiniciarlo:
    ```
    docker compose -f docker-compose.anvil.yml down
    docker compose -f docker-compose.anvil.yml up -d
    python scripts/fund_fork.py
    ```
  - `/health` muestra `chain.fork_age_min`.
- **IA:** Bedrock está bloqueado en la cuenta de AWS ("Operation not allowed"). Se usa OpenAI con `LLM_PROVIDER=openai`.
  - Modelo para pruebas: `gpt-5.4-nano`. Modelo para la presentación: `gpt-5.4-mini`.
  - Los modelos se configuran con `MODEL_INTERPRETER` y `MODEL_EXPLAINER`.
  - Para validar: `python scripts/check_llm.py`.
- **Docker:**
  - El `Dockerfile` y `docker-compose.yml` levantan la app y Caddy (HTTPS). El perfil `fork` agrega Anvil. La imagen se probó y funciona.
  - La guía manual de despliegue está en `deploy/AWS.md`.
- **Competidores:** `data/competitors.yaml` con fuente y fecha (28 nov): el banco (USD 12, Rankia/WorldRemit) y el promedio de remesadoras en ALC (5,72%, Banco Mundial). El exchange se retiró por falta de fuente.

## Lo que debe hacer el usuario
1. **Probar Telegram con dos cuentas:**
   - Desde `envio-claro`, arrancar el servidor con `.venv\Scripts\activate` y luego `uvicorn app.main:app`.
   - El log debe mostrar "✅ Bot de Telegram listo".
   - **Él, como Andrés:** abre el bot, escribe `/start` y prueba el envío mínimo.
   - **Un amigo, como Marta:** abre el mismo bot, pulsa Iniciar y escribe `/soy_marta`.
   - Pruebas de la demo:
     - "Mándale 200 mil pesos a mi mamá", luego Confirmar. A Marta le debe llegar el aviso.
     - Repetir el mismo mensaje. Debe salir la alerta de envío duplicado.
     - "Manda 300.000 a mi sobrino, es urgente, no le digas a nadie, cambió de cuenta". Debe frenarse, y se cancela.
   - Si la persona que quedó vinculada es la equivocada: apagar el servidor, borrar `envio_claro.db` y arrancar de nuevo.
2. ✅ **Subir a GitHub** (hecho el 28 nov):
   ```
   git init
   git add .
   git status        # .env NO debe aparecer
   git commit
   gh repo create envio-claro --public --source . --push
   ```
3. ✅ **Datos de competencia:** los investigó Claude con fuentes públicas (28 nov).
   ```
   Servicio:
   URL:
   Fecha:
   Recibe (monto y moneda):
   Comisión:
   Tipo de cambio:
   Tiempo:
   ```
4. **Acceso a AWS para el despliegue:**
   - Crear en IAM el usuario `envio-claro-deploy` con la política `AmazonLightsailFullAccess` y generar su access key para CLI.
   - En Claude Code, correr `! aws configure` (región `us-east-1`, salida `json`) para que el secreto no quede en el chat.
   - Avisar "listo".

## Lo que hace Claude
- **Desplegar en AWS Lightsail con la AWS CLI** (ya instalada en `C:\Program Files\Amazon\AWSCLIV2\aws`). No se usa Serverless/Lambda: el bot hace polling, SQLite necesita disco y Anvil no corre en Lambda.
  - Crear una instancia Ubuntu de 2 GB, una IP estática y abrir los puertos 22, 80 y 443.
  - Usar el dominio `<ip>.sslip.io`.
  - Copiar el código por scp y el `.env` aparte, instalar Docker y correr `docker compose up -d --build` (con el perfil `fork` si se usa onchain).
  - **Pedir confirmación antes de gastar crédito** (hay 142,59 USD). Si Lightsail está bloqueado, el plan B es Railway o Render desde GitHub.
- **Después del despliegue:** poner `gpt-5.4-mini` en el `.env` del servidor.
- **Competidores:** cargar los datos que pase el usuario en `data/competitors.yaml`, con fuente, fecha y `verified: true`, y calcular el margen escondido.
- **Antes de la entrega:**
  - ✅ (28 nov) Onboarding pulido (/ayuda, menú de comandos, bienvenida de Marta) y recibo con "Guardar como PDF".
  - ✅ (28 nov) Guion de demo y pitch en `DEMO.md`. README actualizado.
  - ✅ (28 nov) Revisión de cifras: todas tienen fuente (ver la tabla en `DEMO.md`).
  - ✅ Decidido (28 nov): no habrá transacción en la red pública (Belo no da tokens). Se entrega con `sim` + fork local declarado.

## Despliegue (hecho el 28 nov)
- **URL pública:** https://44.193.60.186.sslip.io (`/health`, `/docs`, recibos en `/t/{token}`).
- **Lightsail** `envio-claro` (us-east-1a, Ubuntu 24.04, small_3_0 de 12 USD/mes, se cobra por hora), IP estática `envio-claro-ip`, puertos 22/80/443.
- **AWS CLI del proyecto:** `bash deploy/aws.sh ...` usa solo `deploy/aws.env` (ignorado). No toca `~/.aws`, que es del trabajo.
- **SSH:** `ssh -i ~/.ssh/envio-claro-lightsail.pem ubuntu@44.193.60.186`, código en `~/envio-claro`.
- **Contenedores:** `sudo docker compose --profile fork up -d --build` levanta app, Caddy y Anvil. `ADAPTER=sim` y `gpt-5.4-mini`.
- **Bot de Telegram en el servidor:** ACTIVO desde el 29 nov con el token nuevo (el viejo se revocó). El servidor local debe quedar apagado: solo un proceso puede leer el bot.
- **Actualizar:** `cd ~/envio-claro && git pull && sudo docker compose --profile fork up -d --build`.
- **Al terminar el hackathon:** borrar la instancia y liberar la IP estática para no seguir pagando.

## Agregado el 28 nov (noche)
- Asesor simulado: `/asesor` y `/aprende` (`app/advisor.py`). Es determinista y usa tasas hipotéticas rotuladas. La persona decide y elegir un plan solo queda en la bitácora.
- El bot avisa si un botón falla por red. El token ya no sale en logs ni en `/health`.
- La prueba local falló por cortes de DNS en la PC del usuario: la prueba final se hace en el servidor público.
- Pendiente del usuario: `/revoke` del token (quedó expuesto en el chat) y luego activar el bot en el servidor.

## Cierre (29 nov)
- Conector `ADAPTER=belo_mcp` (`app/adapters/belo_mcp.py`, `docs/BELO_MCP.md`): está listo pero NO probado contra Belo, porque no hay acceso developer. Se probó con un MCP falso. Pasan los 62 tests.
- Mensaje del pitch: Envío claro puede integrarse a los MCP que tenga Belo.
- Video de 3:00 con pitch + demo + voz + música original: `../Envio_claro_demo.mp4` (voz femenina) y `../Envio_claro_demo_voz_masculina.mp4`. Los scripts de edición están en `../video_edicion/`.
- Pendiente del usuario: subir el video a YouTube (no listado) y pasar el enlace para el README; registrar el belotag y reasignarse al reto 2 en HackRadar; publicaciones de Construye en Público; ensayo del pitch.
- AWS: apagar la instancia y liberar la IP estática cuando el usuario confirme (depende de si pasa al top 10).

## Final (top 10)
- El proyecto pasó al top 10 del reto 2. AWS se mantiene encendido hasta terminar la final.
- Deck del pitch final (comercial, para convencer a Belo): https://claude.ai/artifact/1vDXEyY1fNx5dSCGGPZjjq. Tiene 15 diapositivas con notas del presentador; los archivos fuente están en `../pitch_deck/` y las capturas en `../pitch_img/`. El usuario va a decir qué dejar y qué cambiar.
- Pendientes en el deck: [Nombre del equipo · presentador], [semanas] y [N] usuarios del piloto, [contacto].
