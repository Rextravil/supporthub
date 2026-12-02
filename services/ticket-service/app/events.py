"""Publicação de eventos de domínio no Redis.

O ticket-service não envia e-mails diretamente: ele publica um evento
(ex.: ``ticket.created``) em uma fila Redis e o ``notification-worker``
consome essa fila de forma assíncrona. Isso desacopla os serviços — se o
servidor de e-mail estiver lento, a abertura de chamados não é afetada.
"""
from __future__ import annotations

import itertools
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

import redis

logger = logging.getLogger(__name__)

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
EVENTS_QUEUE = os.getenv("EVENTS_QUEUE", "helpdesk:ticket_events")

_client = redis.Redis.from_url(
    REDIS_URL, decode_responses=True, socket_timeout=2, socket_connect_timeout=2
)
# Contador local usado apenas se o Redis estiver fora do ar
_local_counter = itertools.count(1)


def publish(event_type: str, data: dict[str, Any]) -> bool:
    """Coloca um evento na fila. Retorna False (sem lançar erro) se o Redis falhar."""
    message = json.dumps(
        {
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data,
        },
        default=str,
        ensure_ascii=False,
    )
    try:
        _client.lpush(EVENTS_QUEUE, message)
        logger.info("Evento publicado: %s", event_type)
        return True
    except redis.RedisError as exc:
        logger.warning("Falha ao publicar evento %s: %s", event_type, exc)
        return False


def next_counter(key: str) -> int:
    """Incrementa um contador global no Redis (fallback: contador local)."""
    try:
        return int(_client.incr(key))
    except redis.RedisError:
        return next(_local_counter)


def redis_is_healthy() -> bool:
    try:
        return bool(_client.ping())
    except redis.RedisError:
        return False
