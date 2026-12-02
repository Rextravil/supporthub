"""Testes unitários da montagem de notificações (rodam sem Redis nem SMTP)."""
from notifications import agent_email, build_notifications

TICKET = {
    "id": 7,
    "subject": "Erro no login",
    "description": "Não consigo entrar",
    "customer_name": "Maria",
    "customer_email": "maria@example.com",
    "channel": "portal",
    "status": "aberto",
    "priority": "alta",
    "assigned_to": "Ana",
}


def test_ticket_criado_gera_dois_emails():
    msgs = build_notifications({"type": "ticket.created", "data": TICKET})
    assert [m.to for m in msgs] == ["maria@example.com", "ana@supporthub.local"]
    assert "#7" in msgs[0].subject


def test_mudanca_de_status():
    event = {"type": "ticket.status_changed", "data": {**TICKET, "status": "resolvido"}}
    (msg,) = build_notifications(event)
    assert msg.subject.endswith("Resolvido")


def test_comentario_do_proprio_cliente_nao_notifica():
    data = {**TICKET, "comment": {"author": "Maria", "body": "ainda com erro"}}
    assert build_notifications({"type": "ticket.commented", "data": data}) == []


def test_comentario_do_agente_notifica_cliente():
    data = {**TICKET, "comment": {"author": "Ana", "body": "Pode tentar de novo?"}}
    (msg,) = build_notifications({"type": "ticket.commented", "data": data})
    assert "Pode tentar de novo?" in msg.body


def test_evento_desconhecido_ou_incompleto():
    assert build_notifications({"type": "outro", "data": TICKET}) == []
    assert build_notifications({"type": "ticket.created", "data": {}}) == []


def test_agent_email():
    assert agent_email("Ana Souza", "x.com") == "ana.souza@x.com"
    assert agent_email(None, "x.com") == "fila@x.com"
