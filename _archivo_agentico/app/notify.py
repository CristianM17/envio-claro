"""Notificador. Por defecto guarda los mensajes en memoria (sirve para tests y demo sin Telegram).
El bot de Telegram lo reemplaza con `set_notifier` al arrancar."""
import logging

log = logging.getLogger("notify")


class Notifier:
    def __init__(self):
        self.outbox: list[dict] = []

    def send(self, chat_id: str | None, text: str, action_id: int | None = None) -> None:
        """Si `action_id` viene, el mensaje lleva botones [Aprobar] [Rechazar]."""
        self.outbox.append({"chat_id": chat_id, "text": text, "action_id": action_id})
        log.info("NOTIFY chat=%s action=%s: %s", chat_id, action_id, text)


_notifier: Notifier = Notifier()


def get_notifier() -> Notifier:
    return _notifier


def set_notifier(n: Notifier) -> None:
    global _notifier
    _notifier = n
