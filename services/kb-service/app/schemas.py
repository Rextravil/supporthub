"""Esquemas Pydantic da API da base de conhecimento."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ArticleIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    category: str = Field(min_length=2, max_length=60)
    tags: str = Field(default="", max_length=300, description="Separadas por vírgula")
    content: str = Field(min_length=10)


class ArticleOut(ArticleIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    views: int
    helpful_yes: int
    helpful_no: int
    created_at: datetime
    updated_at: datetime


class SearchResult(BaseModel):
    """Resultado de busca: artigo resumido + relevância de 0 a 1."""

    id: int
    title: str
    category: str
    snippet: str
    score: float


class Feedback(BaseModel):
    helpful: bool
