# Despliegue en AWS Lightsail (una sola máquina)

Resultado: `https://TU-SUBDOMINIO.duckdns.org` con la API, la página de recibo, el bot de Telegram y (opcional) el fork de Arbitrum, todo con HTTPS automático.

Costo: elige el plan de **2 GB de RAM** (el fork de Anvil usa memoria). Mira el precio mensual en la pantalla de creación; tu crédito de AWS lo cubre de sobra para unos días. **Antes de empezar, crea una alerta de presupuesto** (Billing → Budgets).

## A. En la consola de AWS (una sola vez)

1. **Lightsail → Create instance**: región cercana, *Linux/Unix → OS Only → Ubuntu 24.04 LTS*, plan de 2 GB. Nómbrala `envio-claro`.
2. Pestaña **Networking** de la instancia:
   - Crea una **IP estática** y asígnala a la instancia (si no, la IP cambia al reiniciar).
   - En *IPv4 Firewall* deben estar abiertos **SSH (22), HTTP (80) y HTTPS (443)**. Agrega HTTPS si falta.
3. En **duckdns.org** inicia sesión, crea un subdominio (por ejemplo `envioclaro`) y pon como IP la IP estática. Tu dominio será `envioclaro.duckdns.org`.

## B. En el servidor

Abre el terminal desde Lightsail (botón *Connect using SSH*, no necesita llaves) y ejecuta:

```bash
# 1) Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker

# 2) El código (el repositorio público de GitHub; la raíz del repo es la carpeta envio-claro)
git clone https://github.com/TU_USUARIO/TU_REPO.git envio-claro
cd envio-claro

# 3) Configuración (los secretos SOLO viven en este archivo del servidor)
cp .env.example .env
chmod 600 .env
nano .env
```

Qué poner en `.env` del servidor:

```
DOMAIN=envioclaro.duckdns.org
TELEGRAM_BOT_TOKEN=...            # el del bot
LLM_PROVIDER=openai
OPENAI_API_KEY=...
MODEL_INTERPRETER=...             # el modelo que elijas para la presentación
MODEL_EXPLAINER=...
ADAPTER=sim                       # o 'onchain' si vas a usar el fork (ver más abajo)
```

```bash
# 4) Arrancar (modo simulado)
docker compose up -d --build
docker compose logs -f app        # debe decir: ✅ Bot de Telegram listo
curl https://envioclaro.duckdns.org/health
```

La primera vez, Caddy pide el certificado HTTPS (tarda ~1 minuto). Si falla, revisa que el puerto 443 esté abierto y que el subdominio apunte a la IP estática.

## C. Con el fork de Arbitrum (ejecución on-chain demostrable)

Agrega al `.env` del servidor:

```
ADAPTER=onchain
ONCHAIN_RPC_URL=http://anvil:8545
```

```bash
docker compose --profile fork up -d --build
docker compose exec app python scripts/fund_fork.py      # fondea la billetera de PRUEBA con COLt del fork
docker compose logs -f app
```

El recibo dirá "Ejecutado en: fork local de Arbitrum (Anvil)". Es una copia de la red: las transacciones no aparecen en un explorador público. **No pongas una clave privada real en ningún caso.**

Si el fork se reinicia, hay que volver a correr `fund_fork.py`.

## D. Día a día

```bash
docker compose ps                       # estado
docker compose logs -f app              # registros
git pull && docker compose up -d --build   # actualizar el código
docker compose down                     # apagar (los datos quedan en el volumen)
```

## E. Antes de la entrega

- [ ] `https://TU_DOMINIO/health` responde `ok`, con `telegram.running: true` y `llm` correcto.
- [ ] El enlace de recibo que manda el bot abre en el celular.
- [ ] Probado el flujo completo: envío normal, duplicado y mensaje de estafa.
- [ ] El repositorio público **no contiene** `.env` ni claves (`git log -p | grep -i "sk-"` no debe encontrar nada).
- [ ] Si algo falla en vivo: `ADAPTER=sim` y `docker compose up -d` vuelve al modo simulado en un minuto.
