"""Bot de Telegram: envía las propuestas con botones [Aprobar] [Rechazar] y recibe la decisión.

Envío: HTTP directo a la Bot API (síncrono, sin lío de event loops con FastAPI).
Recepción: python-telegram-bot con polling en un hilo aparte.
Sin TELEGRAM_BOT_TOKEN no arranca nada y las aprobaciones se hacen por la API REST.
"""
import asyncio
import logging
import threading

import httpx

from app import orchestrator
from app.config import settings
from app.db import SessionLocal
from app.models import User
from app.notify import Notifier, set_notifier

log = logging.getLogger("telegram")
API = "https://api.telegram.org/bot{token}/{method}"


class TelegramNotifier(Notifier):
    def __init__(self, token: str, default_chat: str = ""):
        super().__init__()
        self.token, self.default_chat = token, default_chat

    def send(self, chat_id, text, action_id=None):
        super().send(chat_id, text, action_id)  # también queda en el outbox
        chat = chat_id or self.default_chat
        if not chat:
            log.warning("Sin chat de Telegram: configura TELEGRAM_CHAT_ID")
            return
        body = {"chat_id": chat, "text": text}
        if action_id is not None:
            body["reply_markup"] = {"inline_keyboard": [[
                {"text": "✅ Aprobar", "callback_data": f"approve:{action_id}"},
                {"text": "❌ Rechazar", "callback_data": f"reject:{action_id}"}]]}
        try:
            httpx.post(API.format(token=self.token, method="sendMessage"), json=body, timeout=10).raise_for_status()
        except Exception as e:  # un fallo de Telegram no debe romper el flujo financiero
            log.error("No pude enviar a Telegram: %s", e)


def _authorized(chat_id: int) -> bool:
    """Solo el chat del usuario puede aprobar."""
    with SessionLocal() as db:
        user = db.query(User).first()
        allowed = (user.telegram_chat_id if user else None) or settings.telegram_chat_id
    return bool(allowed) and str(chat_id) == str(allowed)


async def _on_button(update, context):
    q = update.callback_query
    await q.answer()
    if not _authorized(q.message.chat_id):
        await q.edit_message_text("No autorizado.")
        return
    verb, _, raw_id = q.data.partition(":")
    fn = orchestrator.approve_action if verb == "approve" else orchestrator.reject_action

    def run():
        with SessionLocal() as db:
            fn(db, int(raw_id), via="telegram")

    try:
        await asyncio.to_thread(run)
        mark = "✅ Aprobado" if verb == "approve" else "❌ Rechazado"
        await q.edit_message_text(f"{q.message.text}\n\n{mark}")
    except orchestrator.OrchestratorError as e:
        await q.edit_message_text(f"{q.message.text}\n\n⚠️ {e}")


def start_telegram():
    """Arranca el bot en un hilo. Devuelve la función para detenerlo."""
    if not settings.telegram_bot_token:
        log.info("TELEGRAM_BOT_TOKEN vacío: aprobaciones solo por API REST")
        return lambda: None

    from telegram.ext import Application, CallbackQueryHandler

    set_notifier(TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id))
    holder: dict = {}

    def run():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        app = Application.builder().token(settings.telegram_bot_token).build()
        app.add_handler(CallbackQueryHandler(_on_button))
        holder["app"], holder["loop"] = app, loop
        app.run_polling(stop_signals=None, close_loop=False)  # stop_signals=None: no es el hilo principal

    threading.Thread(target=run, daemon=True, name="telegram").start()

    def stop():
        app, loop = holder.get("app"), holder.get("loop")
        if app and loop and app.running:
            loop.call_soon_threadsafe(app.stop_running)

    return stop
