"""notification-worker: consumidor assíncrono de eventos do help desk.

Loop principal:
1. ``BRPOP`` na fila Redis ``helpdesk:ticket_events`` (bloqueia até 5 s
   esperando um evento — não gasta CPU à toa).
2. Converte o evento em e-mails (``notifications.build_notifications``).
3. Envia via SMTP. Em desenvolvimento usamos o **Mailpit** (imagem do
   Docker Hub ``axllent/mailpit``), que captura os e-mails e mostra numa
   interface web em http://localhost:8025.
4. Se o envio falhar, o evento vai para uma *dead-letter queue*
   (``helpdesk:ticket_events:dlq``) para análise/reprocessamento.

Métricas Prometheus em ``:8000/metrics``. Encerra de forma limpa ao receber
SIGTERM (o Kubernetes envia SIGTERM antes de matar o pod).
"""
from __future__ import annotations

import json
import logging
import os
import signal
import smtplib
import time
from email.message import EmailMessage

import redis
from prometheus_client import Counter, Gauge, start_http_server

from notifications import Notification, build_notifications

SERVICE_NAME = os.getenv("SERVICE_NAME", "notification-worker")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
EVENTS_QUEUE = os.getenv("EVENTS_QUEUE", "helpdesk:ticket_events")
DLQ = f"{EVENTS_QUEUE}:dlq"
SMTP_HOST = os.getenv("SMTP_HOST", "mailpit")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
MAIL_FROM = os.getenv("MAIL_FROM", "SupportHub <suporte@supporthub.local>")
AGENTS_DOMAIN = os.getenv("AGENTS_DOMAIN", "supporthub.local")
METRICS_PORT = int(os.getenv("METRICS_PORT", "8000"))

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format='{"time":"%(asctime)s","level":"%(levelname)s","service":"'
    + SERVICE_NAME
    + '","message":"%(message)s"}',
)
logger = logging.getLogger(SERVICE_NAME)

EVENTS_PROCESSED = Counter("helpdesk_events_processed_total", "Eventos consumidos", ["type"])
NOTIFICATIONS = Counter(
    "helpdesk_notifications_total", "E-mails de notificação", ["type", "result"]
)
QUEUE_SIZE = Gauge("helpdesk_events_queue_size", "Eventos aguardando na fila")
DLQ_SIZE = Gauge("helpdesk_events_dlq_size", "Eventos na dead-letter queue")

_running = True


def _stop(signum, _frame):
    """Handler de SIGTERM/SIGINT: termina o evento atual e sai do loop."""
    global _running
    logger.info("Sinal %s recebido, encerrando...", signum)
    _running = False


def send_email(notification: Notification) -> None:
    msg = EmailMessage()
    msg["From"] = MAIL_FROM
    msg["To"] = notification.to
    msg["Subject"] = notification.subject
    msg.set_content(notification.body)
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=5) as smtp:
        smtp.send_message(msg)


def handle(raw: str, client: redis.Redis) -> None:
    """Processa um evento bruto (JSON) vindo da fila."""
    try:
        event = json.loads(raw)
    except json.JSONDecodeError:
        logger.error("Evento inválido descartado")
        client.lpush(DLQ, raw)
        return

    kind = event.get("type", "desconhecido")
    EVENTS_PROCESSED.labels(kind).inc()
    for n in build_notifications(event, AGENTS_DOMAIN):
        try:
            send_email(n)
            NOTIFICATIONS.labels(kind, "enviado").inc()
            logger.info("E-mail enviado para %s: %s", n.to, n.subject)
        except (OSError, smtplib.SMTPException) as exc:
            NOTIFICATIONS.labels(kind, "falha").inc()
            logger.error("Falha ao enviar e-mail para %s: %s", n.to, exc)
            client.lpush(DLQ, raw)
            return


def main() -> None:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    start_http_server(METRICS_PORT)
    logger.info("Worker iniciado; ouvindo a fila %s", EVENTS_QUEUE)

    client = redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=3)
    while _running:
        try:
            QUEUE_SIZE.set(client.llen(EVENTS_QUEUE))
            DLQ_SIZE.set(client.llen(DLQ))
            item = client.brpop([EVENTS_QUEUE], timeout=5)
            if item is None:
                continue
            _queue, raw = item
            handle(raw, client)
        except redis.RedisError as exc:
            logger.warning("Redis indisponível (%s); nova tentativa em 3 s", exc)
            time.sleep(3)
    logger.info("Worker finalizado")


if __name__ == "__main__":
    main()
