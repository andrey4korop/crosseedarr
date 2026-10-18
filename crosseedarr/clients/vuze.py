"""Адаптер Vuze.

Vuze експонує Transmission-сумісний JSON-RPC (плагін Transmission), тому
використовуємо той самий протокол, що й для Transmission.
"""

from __future__ import annotations

from .transmission import TransmissionClient, TransmissionError


class VuzeError(TransmissionError):
    pass


class VuzeClient(TransmissionClient):
    pass
