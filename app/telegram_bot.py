"""Bot de Telegram: la experiencia de Andrés. Pide, compara, confirma con botones y recibe avisos.

Envío: HTTP directo a la Bot API (síncrono, sin lío de event loops con FastAPI).
Recepción: python-telegram-bot con polling en un hilo aparte.
Sin TELEGRAM_BOT_TOKEN no arranca nada y todo se puede hacer por la API REST.
"""
import asyncio
import logging
import threading

import httpx

from app import advisor, audit, texts
from app import transfers as svc
from app.adapters import get_adapter
from app.config import settings
from app.db import SessionLocal
from app.models import Recipient, User
from app.notify import Buttons, Notifier, get_notifier, set_notifier

log = logging.getLogger("telegram")
# Estado visible en /health: así se sabe si el bot realmente arrancó (y si no, por qué)
STATE: dict = {"enabled": False, "running": False, "username": None, "error": None}
API = "https://api.telegram.org/bot{token}/{method}"


def _redact(text: str) -> str:
    """Quita el token del bot de cualquier texto que vaya a un log o a /health."""
    tok = settings.telegram_bot_token
    return str(text).replace(tok, "<TOKEN>") if tok else str(text)


class TelegramNotifier(Notifier):
    def __init__(self, token: str):
        super().__init__()
        self.token = token

    def send(self, chat_id, text, buttons: Buttons | None = None):
        super().send(chat_id, text, buttons)  # también queda en el outbox
        del self.outbox[:-200]
        if not chat_id:
            log.warning("Mensaje sin chat de destino (¿falta /start o /soy_marta?)")
            return
        body = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
        if buttons:
            body["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row]
                                                        for row in buttons]}
        try:
            httpx.post(API.format(token=self.token, method="sendMessage"), json=body, timeout=10).raise_for_status()
        except Exception as e:  # un fallo de Telegram no debe romper el envío de dinero
            log.error("No pude enviar a Telegram: %s", _redact(e))


def _owner(db, chat_id) -> User | None:
    user = db.query(User).first()
    return user if user and user.telegram_chat_id == str(chat_id) else None


def _say(chat_id, text):
    get_notifier().send(str(chat_id), text)


# ---------------------------------------------------------------- lógica de cada interacción (síncrona)

def do_start(chat_id: int) -> None:
    with SessionLocal() as db:
        user = db.query(User).first()
        allowed = settings.telegram_chat_id in ("", str(chat_id))
        if user.telegram_chat_id not in (None, str(chat_id)) or not allowed:
            _say(chat_id, "Este asistente de demostración ya está vinculado a otra persona. "
                          "Si eres quien recibe el dinero, escribe /soy_marta.")
            return
        user.telegram_chat_id = str(chat_id)
        db.commit()
    for msg in texts.ONBOARDING[:-1]:
        _say(chat_id, msg)
    get_notifier().send(str(chat_id), texts.ONBOARDING[-1], [[("🚀 Probar con un envío mínimo", "demo:first")]])


def do_marta(chat_id: int) -> None:
    with SessionLocal() as db:
        marta = db.query(Recipient).filter_by(alias="Marta").first()
        marta.telegram_chat_id = str(chat_id)
        db.commit()
    _say(chat_id, texts.MARTA_WELCOME)


def do_help(chat_id: int) -> None:
    _say(chat_id, texts.HELP)


ADVISOR_BUTTONS = [[("🔍 Profundizar", "adv:deep")],
                   [("💰 Me interesa apartar 10%", "adv:save10"), ("🏦 Aporte a pensión", "adv:pension")],
                   [("No, gracias", "adv:no")]]


def do_advisor(chat_id: int) -> None:
    with SessionLocal() as db:
        user = _owner(db, chat_id)
        if not user:
            _say(chat_id, "Escribe /start para empezar.")
            return
        msg = advisor.advisor_message(advisor.summarize(db, user))
    get_notifier().send(str(chat_id), msg, ADVISOR_BUTTONS)


def do_learn(chat_id: int) -> None:
    rows = [[(title, f"learn:{key}")] for key, (title, _) in advisor.GUIDES.items()]
    get_notifier().send(str(chat_id), "📚 Aprende en 1 minuto. Elige un tema:", rows)


def _advisor_button(db, user, choice: str, chat_id: int) -> str:
    s = advisor.summarize(db, user)
    if choice == "deep":
        get_notifier().send(str(chat_id), advisor.deep_message(s),
                            [[("💰 Me interesa apartar 10%", "adv:save10"), ("🏦 Aporte a pensión", "adv:pension")]])
        return "🔍 Profundizando"
    # La persona decide; solo queda constancia en la bitácora. No se mueve plata.
    audit.append(db, user.id, "user", "advisor_choice", {"choice": choice, "simulated": True})
    db.commit()
    _say(chat_id, advisor.plan_message(choice, s))
    return "👌 Anotado"


def do_balance(chat_id: int) -> None:
    with SessionLocal() as db:
        user = _owner(db, chat_id)
        if not user:
            return
        bal = get_adapter().get_balances(user.wallet_address)
    lines = [f"• {texts.money(v, k)}" for k, v in bal.items()] or ["(sin saldo)"]
    _say(chat_id, "Tu saldo (simulado):\n" + "\n".join(lines))


def do_text(chat_id: int, text: str, update_id: int) -> None:
    with SessionLocal() as db:
        user = _owner(db, chat_id)
        if not user:
            _say(chat_id, "Escribe /start para empezar.")
            return
        try:
            svc.request_transfer(db, user, text, idempotency_key=f"tg:{update_id}")
        except svc.TransferError as e:
            _say(chat_id, f"🤔 {e.message}")


def do_button(chat_id: int, data: str) -> str:
    """Devuelve la marca para mostrar sobre el mensaje original."""
    verb, _, raw = data.partition(":")
    with SessionLocal() as db:
        user = _owner(db, chat_id)
        if not user:
            return "No autorizado."
        try:
            if verb == "learn" and raw in advisor.GUIDES:
                _say(chat_id, advisor.guide_message(raw))
                return "📚"
            if verb == "adv" and raw in ("deep", "save10", "pension", "no"):
                return _advisor_button(db, user, raw, chat_id)
            if verb == "demo":
                svc.request_transfer(db, user, "Mándale 20 mil pesos a mi mamá")
                return "🚀 Probando…"
            if verb in ("confirm", "confirm_ack"):
                svc.confirm(db, int(raw), via="telegram", acknowledge_risk=(verb == "confirm_ack"))
                return "✅ Confirmado"
            if verb == "cancel":
                svc.cancel(db, int(raw), via="telegram")
                return "❌ Cancelado"
        except svc.TransferError as e:
            return f"⚠️ {e.message}"
        except Exception as e:  # red caída, etc.: avisar en vez de quedarse callado
            log.exception("Fallo al procesar el botón %s: %s", verb, _redact(e))
            return "⚠️ No pude completar la acción por un problema técnico. No se movió plata: inténtalo de nuevo."
    return "Acción desconocida."


# ---------------------------------------------------------------- python-telegram-bot

async def _cmd_start(update, context):
    await asyncio.to_thread(do_start, update.effective_chat.id)


async def _cmd_marta(update, context):
    await asyncio.to_thread(do_marta, update.effective_chat.id)


async def _cmd_ayuda(update, context):
    await asyncio.to_thread(do_help, update.effective_chat.id)


async def _cmd_asesor(update, context):
    await asyncio.to_thread(do_advisor, update.effective_chat.id)


async def _cmd_aprende(update, context):
    await asyncio.to_thread(do_learn, update.effective_chat.id)


async def _cmd_saldo(update, context):
    await asyncio.to_thread(do_balance, update.effective_chat.id)


async def _on_text(update, context):
    await asyncio.to_thread(do_text, update.effective_chat.id, update.message.text, update.update_id)


async def _on_button(update, context):
    q = update.callback_query
    await q.answer()
    mark = await asyncio.to_thread(do_button, q.message.chat_id, q.data)
    try:
        await q.edit_message_reply_markup(reply_markup=None)  # quita los botones: no se puede pulsar dos veces
    except Exception:
        pass
    if mark.startswith(("⚠️", "No autorizado")):
        _say(q.message.chat_id, mark)


async def _on_error(update, context):
    """Errores de red con Telegram: una línea en el log (sin token) y, si hubo un chat, un aviso."""
    err = context.error
    from telegram.error import NetworkError
    if isinstance(err, NetworkError):
        log.warning("Sin conexión con Telegram (se reintenta solo): %s", _redact(err))
        return
    log.error("Error del bot: %s", _redact(err), exc_info=err)
    chat = getattr(update, "effective_chat", None)
    if chat:
        _say(chat.id, "⚠️ Tuve un problema técnico con tu último mensaje. No se movió plata: inténtalo de nuevo.")


def start_telegram():
    """Arranca el bot en un hilo. Devuelve la función para detenerlo."""
    if not settings.telegram_bot_token:
        log.info("TELEGRAM_BOT_TOKEN vacío: todo por la API REST")
        return lambda: None

    from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

    STATE.update(enabled=True, running=False, username=None, error=None)
    set_notifier(TelegramNotifier(settings.telegram_bot_token))
    holder: dict = {}

    async def on_ready(app):
        me = await app.bot.get_me()
        try:  # menú de comandos visible en Telegram
            from telegram import BotCommand
            await app.bot.set_my_commands([BotCommand("start", "Empezar"), BotCommand("saldo", "Ver mi saldo"),
                                           BotCommand("asesor", "Ahorro, inversión y pensión (simulado)"),
                                           BotCommand("aprende", "Guías de 1 minuto"),
                                           BotCommand("ayuda", "Ejemplos y ayuda"),
                                           BotCommand("soy_marta", "Soy quien recibe el dinero")])
        except Exception as e:
            log.warning("No pude registrar el menú de comandos: %s", _redact(e))
        STATE.update(running=True, username=me.username, error=None)
        log.warning("✅ Bot de Telegram listo: https://t.me/%s", me.username)

    def run():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            app = Application.builder().token(settings.telegram_bot_token).post_init(on_ready).build()
            app.add_handler(CommandHandler("start", _cmd_start))
            app.add_handler(CommandHandler("soy_marta", _cmd_marta))
            app.add_handler(CommandHandler("saldo", _cmd_saldo))
            app.add_handler(CommandHandler("ayuda", _cmd_ayuda))
            app.add_handler(CommandHandler("help", _cmd_ayuda))
            app.add_handler(CommandHandler("asesor", _cmd_asesor))
            app.add_handler(CommandHandler("aprende", _cmd_aprende))
            app.add_handler(CallbackQueryHandler(_on_button))
            app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, _on_text))
            app.add_error_handler(_on_error)
            holder["app"], holder["loop"] = app, loop
            app.run_polling(stop_signals=None, close_loop=False)  # no es el hilo principal
        except Exception as e:  # token inválido, sin internet...: que se vea claro, no que muera en silencio
            STATE.update(running=False, error=_redact(f"{type(e).__name__}: {e}"))
            log.error("❌ El bot de Telegram NO arrancó: %s. Revisa TELEGRAM_BOT_TOKEN en .env", _redact(e))

    threading.Thread(target=run, daemon=True, name="telegram").start()

    def stop():
        app, loop = holder.get("app"), holder.get("loop")
        if app and loop and app.running:
            loop.call_soon_threadsafe(app.stop_running)

    return stop
