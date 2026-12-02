"""Esquemas Pydantic: validam a entrada e definem o formato JSON da API."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["aberto", "em_andamento", "aguardando_cliente", "resolvido", "fechado"]
Priority = Literal["baixa", "media", "alta", "urgente"]
Channel = Literal["portal", "email", "chat"]

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class TicketCreate(BaseModel):
    """Dados para abrir um chamado. Se ``priority`` não vier, ela é calculada."""

    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=10_000)
    customer_name: str = Field(min_length=2, max_length=120)
    customer_email: str = Field(pattern=EMAIL_PATTERN, max_length=200)
    channel: Channel = "portal"
    priority: Priority | None = None


class TicketUpdate(BaseModel):
    """Campos que um agente pode alterar (todos opcionais)."""

    status: Status | None = None
    priority: Priority | None = None
    assigned_to: str | None = Field(default=None, max_length=120)


class CommentCreate(BaseModel):
    author: str = Field(min_length=2, max_length=120)
    body: str = Field(min_length=1, max_length=10_000)
    is_internal: bool = False


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    author: str
    body: str
    is_internal: bool
    created_at: datetime


class TicketSummary(BaseModel):
    """Chamado sem a lista de comentários (usado em listagens e eventos)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    subject: str
    description: str
    customer_name: str
    customer_email: str
    channel: str
    status: str
    priority: str
    assigned_to: str | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None


class TicketOut(TicketSummary):
    """Chamado completo, com comentários."""

    comments: list[CommentOut] = []


class TicketStats(BaseModel):
    total: int
    by_status: dict[str, int]
    by_priority: dict[str, int]
    by_agent: dict[str, int]
