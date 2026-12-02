"""ticket-service: API REST de chamados do SupportHub (help desk).

Responsabilidades:
* Abrir, listar, consultar e atualizar chamados.
* Registrar comentários (respostas e notas internas).
* Automação: triagem de prioridade e distribuição round-robin entre agentes.
* Publicar eventos no Redis para o notification-worker.

Endpoints operacionais:
* ``GET /health``  -> liveness (o processo está vivo?)
* ``GET /ready``   -> readiness (banco e Redis respondem?)
* ``GET /metrics`` -> métricas no formato Prometheus
* ``GET /docs``    -> documentação interativa (Swagger) gerada pelo FastAPI
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Gauge, Histogram
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from . import events
from .automation import classify_priority, parse_agents, pick_agent
from .database import Base, SessionLocal, db_is_healthy, engine, get_db, wait_for_db
from .models import Comment, Ticket
from .observability import PrometheusMiddleware, metrics_response, setup_logging
from .schemas import (
    CommentCreate,
    CommentOut,
    TicketCreate,
    TicketOut,
    TicketStats,
    TicketSummary,
    TicketUpdate,
)

setup_logging()
logger = logging.getLogger("ticket-service")

AGENTS = parse_agents(os.getenv("AGENTS", "Ana,Bruno,Carla"))

# ---------------- Métricas de negócio ----------------
TICKETS_CREATED = Counter(
    "helpdesk_tickets_created_total", "Chamados abertos", ["priority", "channel"]
)
TICKETS_STATUS_CHANGES = Counter(
    "helpdesk_ticket_status_changes_total", "Mudanças de status", ["status"]
)
TICKET_RESOLUTION = Histogram(
    "helpdesk_ticket_resolution_seconds",
    "Tempo entre abertura e resolução do chamado",
    buckets=(60, 300, 900, 3600, 4 * 3600, 24 * 3600, 3 * 24 * 3600),
)
TICKETS_BY_STATUS = Gauge(
    "helpdesk_tickets_by_status", "Quantidade atual de chamados por status", ["status"]
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Na inicialização: espera o banco e cria as tabelas, se não existirem."""
    wait_for_db()
    Base.metadata.create_all(bind=engine)
    logger.info("ticket-service iniciado com agentes: %s", AGENTS)
    yield


app = FastAPI(
    title="SupportHub - Ticket Service",
    description="Gerenciamento de chamados de suporte (help desk).",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(PrometheusMiddleware)


# ---------------- Endpoints operacionais ----------------
@app.get("/health", tags=["ops"])
def health() -> dict:
    """Liveness probe: responde 200 enquanto o processo estiver de pé."""
    return {"status": "ok"}


@app.get("/ready", tags=["ops"])
def ready():
    """Readiness probe: só recebe tráfego se as dependências estiverem ok."""
    checks = {"database": db_is_healthy(), "redis": events.redis_is_healthy()}
    # O Redis é desejável mas não obrigatório (há fallback); o banco é obrigatório.
    code = status.HTTP_200_OK if checks["database"] else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content={"ready": code == 200, "checks": checks})


@app.get("/metrics", tags=["ops"])
def metrics():
    """Atualiza o gauge de chamados por status e expõe todas as métricas."""
    try:
        with SessionLocal() as db:
            rows = db.execute(select(Ticket.status, func.count()).group_by(Ticket.status)).all()
        counts = {s: 0 for s in ("aberto", "em_andamento", "aguardando_cliente", "resolvido", "fechado")}
        counts.update({s: c for s, c in rows})
        for s, c in counts.items():
            TICKETS_BY_STATUS.labels(s).set(c)
    except Exception:  # noqa: BLE001 - métricas nunca devem derrubar o endpoint
        logger.exception("Falha ao calcular métricas de chamados")
    return metrics_response()


# ---------------- Helpers ----------------
def _get_ticket_or_404(db: Session, ticket_id: int) -> Ticket:
    ticket = db.execute(
        select(Ticket).options(selectinload(Ticket.comments)).where(Ticket.id == ticket_id)
    ).scalar_one_or_none()
    if ticket is None:
        raise HTTPException(status_code=404, detail=f"Chamado {ticket_id} não encontrado")
    return ticket


def _summary(ticket: Ticket) -> dict:
    return TicketSummary.model_validate(ticket).model_dump(mode="json")


# ---------------- API de chamados ----------------
@app.post("/tickets", response_model=TicketOut, status_code=201, tags=["tickets"])
def create_ticket(data: TicketCreate, db: Session = Depends(get_db)):
    """Abre um chamado, aplicando triagem automática e atribuição de agente."""
    priority = data.priority or classify_priority(data.subject, data.description)
    agent = pick_agent(AGENTS, events.next_counter("helpdesk:assign_round_robin"))

    ticket = Ticket(
        subject=data.subject,
        description=data.description,
        customer_name=data.customer_name,
        customer_email=data.customer_email,
        channel=data.channel,
        priority=priority,
        assigned_to=agent,
        status="aberto",
    )
    db.add(ticket)
    db.commit()
    ticket = _get_ticket_or_404(db, ticket.id)

    TICKETS_CREATED.labels(priority, data.channel).inc()
    events.publish("ticket.created", _summary(ticket))
    logger.info("Chamado #%s aberto (prioridade=%s, agente=%s)", ticket.id, priority, agent)
    return TicketOut.model_validate(ticket)


@app.get("/tickets", response_model=list[TicketSummary], tags=["tickets"])
def list_tickets(
    status_: str | None = Query(default=None, alias="status"),
    priority: str | None = None,
    assigned_to: str | None = None,
    customer_email: str | None = None,
    q: str | None = Query(default=None, description="Busca no assunto/descrição"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Lista chamados com filtros opcionais, do mais recente para o mais antigo."""
    stmt = select(Ticket)
    if status_:
        stmt = stmt.where(Ticket.status == status_)
    if priority:
        stmt = stmt.where(Ticket.priority == priority)
    if assigned_to:
        stmt = stmt.where(Ticket.assigned_to == assigned_to)
    if customer_email:
        stmt = stmt.where(Ticket.customer_email == customer_email)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Ticket.subject.ilike(like), Ticket.description.ilike(like)))
    stmt = stmt.order_by(Ticket.created_at.desc()).limit(limit).offset(offset)
    return [TicketSummary.model_validate(t) for t in db.execute(stmt).scalars().all()]


@app.get("/tickets/stats", response_model=TicketStats, tags=["tickets"])
def ticket_stats(db: Session = Depends(get_db)):
    """Totais por status, prioridade e agente (alimenta o painel do agente)."""

    def grouped(column) -> dict[str, int]:
        rows = db.execute(select(column, func.count()).group_by(column)).all()
        return {str(k or "sem_agente"): int(v) for k, v in rows}

    by_status = grouped(Ticket.status)
    return TicketStats(
        total=sum(by_status.values()),
        by_status=by_status,
        by_priority=grouped(Ticket.priority),
        by_agent=grouped(Ticket.assigned_to),
    )


@app.get("/tickets/{ticket_id}", response_model=TicketOut, tags=["tickets"])
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    return TicketOut.model_validate(_get_ticket_or_404(db, ticket_id))


@app.patch("/tickets/{ticket_id}", response_model=TicketOut, tags=["tickets"])
def update_ticket(ticket_id: int, data: TicketUpdate, db: Session = Depends(get_db)):
    """Atualiza status/prioridade/agente. Mudança de status gera evento."""
    ticket = _get_ticket_or_404(db, ticket_id)
    old_status = ticket.status

    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(ticket, field, value)

    status_changed = "status" in changes and changes["status"] != old_status
    if status_changed and ticket.status == "resolvido":
        ticket.resolved_at = datetime.now(timezone.utc)
        created = ticket.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        TICKET_RESOLUTION.observe((ticket.resolved_at - created).total_seconds())

    db.commit()
    ticket = _get_ticket_or_404(db, ticket_id)

    if status_changed:
        TICKETS_STATUS_CHANGES.labels(ticket.status).inc()
        events.publish("ticket.status_changed", {**_summary(ticket), "old_status": old_status})
    return TicketOut.model_validate(ticket)


@app.post(
    "/tickets/{ticket_id}/comments", response_model=CommentOut, status_code=201, tags=["tickets"]
)
def add_comment(ticket_id: int, data: CommentCreate, db: Session = Depends(get_db)):
    """Adiciona um comentário. Comentários públicos notificam o cliente."""
    ticket = _get_ticket_or_404(db, ticket_id)
    comment = Comment(ticket_id=ticket.id, **data.model_dump())
    db.add(comment)
    if ticket.status == "aberto" and not data.is_internal:
        ticket.status = "em_andamento"  # primeira resposta coloca o chamado em andamento
    db.commit()
    db.refresh(comment)

    if not data.is_internal:
        events.publish(
            "ticket.commented",
            {**_summary(ticket), "comment": CommentOut.model_validate(comment).model_dump(mode="json")},
        )
    return CommentOut.model_validate(comment)
