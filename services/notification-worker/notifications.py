"""Montagem das mensagens de notificação a partir dos eventos (funções puras).

Cada evento publicado pelo ticket-service vira zero ou mais e-mails:

* ``ticket.created``        -> confirmação para o cliente + aviso para o agente
* ``ticket.status_changed`` -> atualização de status para o cliente
* ``ticket.commented``      -> nova resposta para o cliente (se não foi ele que escreveu)
"""
from __future__ import annotations

from dataclasses import dataclass

STATUS_LABELS = {
    "aberto": "Aberto",
    "em_andamento": "Em andamento",
    "aguardando_cliente": "Aguardando sua resposta",
    "resolvido": "Resolvido",
    "fechado": "Fechado",
}


@dataclass(frozen=True)
class Notification:
    to: str
    subject: str
    body: str


def agent_email(agent: str | None, domain: str) -> str:
    """'Ana Souza' -> 'ana.souza@<domain>' (e-mail fictício do agente)."""
    name = (agent or "fila").strip().lower().replace(" ", ".")
    return f"{name}@{domain}"


def build_notifications(event: dict, agents_domain: str = "supporthub.local") -> list[Notification]:
    """Converte um evento em uma lista de e-mails a enviar."""
    kind = event.get("type")
    t = event.get("data", {})
    ticket_id = t.get("id")
    customer = t.get("customer_email")
    if not ticket_id or not customer:
        return []

    if kind == "ticket.created":
        return [
            Notification(
                to=customer,
                subject=f"[SupportHub] Recebemos seu chamado #{ticket_id}",
                body=(
                    f"Olá, {t.get('customer_name', 'cliente')}!\n\n"
                    f"Seu chamado #{ticket_id} - \"{t.get('subject')}\" foi registrado.\n"
                    f"Prioridade: {t.get('priority')}\n"
                    f"Responsável: {t.get('assigned_to') or 'fila de atendimento'}\n\n"
                    "Você receberá novas mensagens por aqui.\nEquipe SupportHub"
                ),
            ),
            Notification(
                to=agent_email(t.get("assigned_to"), agents_domain),
                subject=f"[SupportHub] Novo chamado #{ticket_id} ({t.get('priority')})",
                body=(
                    f"Um novo chamado foi atribuído a você.\n\n"
                    f"Cliente: {t.get('customer_name')} <{customer}>\n"
                    f"Canal: {t.get('channel')}\n"
                    f"Assunto: {t.get('subject')}\n\n{t.get('description')}"
                ),
            ),
        ]

    if kind == "ticket.status_changed":
        label = STATUS_LABELS.get(t.get("status"), t.get("status"))
        return [
            Notification(
                to=customer,
                subject=f"[SupportHub] Chamado #{ticket_id}: {label}",
                body=(
                    f"Olá, {t.get('customer_name', 'cliente')}!\n\n"
                    f"O status do seu chamado #{ticket_id} mudou para: {label}.\n\nEquipe SupportHub"
                ),
            )
        ]

    if kind == "ticket.commented":
        comment = t.get("comment", {})
        if comment.get("author") == t.get("customer_name"):
            return []  # o próprio cliente comentou: não notifica ele mesmo
        return [
            Notification(
                to=customer,
                subject=f"[SupportHub] Nova resposta no chamado #{ticket_id}",
                body=(
                    f"{comment.get('author', 'Atendente')} respondeu:\n\n"
                    f"{comment.get('body', '')}\n\nEquipe SupportHub"
                ),
            )
        ]

    return []
