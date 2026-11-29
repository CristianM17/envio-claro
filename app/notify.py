"""Notificador. Por defecto guarda los mensajes en memoria (tests y demo sin Telegram).
El bot de Telegram lo reemplaza con `set_notifier` al arrancar."""
import logging

log = logging.getLogger("notify")

# Una fila de botones = lista de (texto, callback_data)
Buttons = list[list[tuple[str, str]]]


class Notifier:
    def __init__(self):
        self.outbox: list[dict] = []

    def send(self, chat_id: str | None, text: str, buttons: Buttons | None = None) -> None:
        self.outbox.append({"chat_id": chat_id, "text": text, "buttons": buttons})
        log.info("NOTIFY chat=%s: %s", chat_id, text.replace("\n", " | ")[:200])


_notifier: Notifier = Notifier()


def get_notifier() -> Notifier:
    return _notifier


def set_notifier(n: Notifier) -> None:
    global _notifier
    _notifier = n
