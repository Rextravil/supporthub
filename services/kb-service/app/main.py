"""kb-service: base de conhecimento / portal de autoatendimento do SupportHub.

Responsabilidades:
* CRUD de artigos de ajuda (FAQ, tutoriais).
* Busca por relevância (usada pelo portal e pelo chatbot).
* Feedback "este artigo ajudou?" e contagem de visualizações.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, db_is_healthy, engine, get_db, wait_for_db
from .models import Article
from .observability import PrometheusMiddleware, metrics_response, setup_logging
from .schemas import ArticleIn, ArticleOut, Feedback, SearchResult
from .search import score_article, tokenize
from .seed import SEED_ARTICLES

setup_logging()
logger = logging.getLogger("kb-service")

# ---------------- Métricas de negócio ----------------
KB_SEARCHES = Counter("helpdesk_kb_searches_total", "Buscas na base de conhecimento", ["found"])
KB_SEARCH_SCORE = Histogram(
    "helpdesk_kb_search_top_score",
    "Relevância do melhor resultado de cada busca",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
KB_FEEDBACK = Counter("helpdesk_kb_feedback_total", "Feedback dos artigos", ["helpful"])

SEED_LOCK_ID = 424242  # id arbitrário do advisory lock do PostgreSQL


def seed_if_empty() -> None:
    """Insere os artigos iniciais se a tabela estiver vazia.

    Usa um *advisory lock* do PostgreSQL para que, com várias réplicas
    subindo ao mesmo tempo no Kubernetes, só uma delas faça o seed.
    """
    with SessionLocal() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": SEED_LOCK_ID})
        if db.scalar(select(func.count()).select_from(Article)) == 0:
            db.add_all(Article(**a) for a in SEED_ARTICLES)
            logger.info("Base de conhecimento populada com %s artigos", len(SEED_ARTICLES))
        db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    wait_for_db()
    Base.metadata.create_all(bind=engine)
    seed_if_empty()
    yield


app = FastAPI(
    title="SupportHub - Knowledge Base Service",
    description="Portal de autoatendimento: artigos de ajuda e perguntas frequentes.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(PrometheusMiddleware)


# ---------------- Endpoints operacionais ----------------
@app.get("/health", tags=["ops"])
def health() -> dict:
    return {"status": "ok"}


@app.get("/ready", tags=["ops"])
def ready():
    ok = db_is_healthy()
    return JSONResponse(
        status_code=status.HTTP_200_OK if ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"ready": ok, "checks": {"database": ok}},
    )


@app.get("/metrics", tags=["ops"])
def metrics():
    return metrics_response()


# ---------------- API ----------------
def _get_or_404(db: Session, article_id: int) -> Article:
    article = db.get(Article, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail=f"Artigo {article_id} não encontrado")
    return article


@app.get("/articles", response_model=list[ArticleOut], tags=["artigos"])
def list_articles(category: str | None = None, db: Session = Depends(get_db)):
    """Lista artigos (opcionalmente filtrando por categoria), mais vistos primeiro."""
    stmt = select(Article)
    if category:
        stmt = stmt.where(Article.category == category)
    stmt = stmt.order_by(Article.views.desc(), Article.id)
    return [ArticleOut.model_validate(a) for a in db.execute(stmt).scalars().all()]


@app.get("/categories", response_model=list[str], tags=["artigos"])
def list_categories(db: Session = Depends(get_db)):
    return list(db.execute(select(Article.category).distinct().order_by(Article.category)).scalars())


@app.get("/search", response_model=list[SearchResult], tags=["artigos"])
def search(
    q: str = Query(min_length=2, description="Pergunta ou palavras-chave"),
    limit: int = Query(default=5, ge=1, le=20),
    min_score: float = Query(default=0.2, ge=0, le=1),
    db: Session = Depends(get_db),
):
    """Busca artigos relevantes para uma pergunta em linguagem natural."""
    tokens = tokenize(q)
    results: list[SearchResult] = []
    for a in db.execute(select(Article)).scalars():
        score = score_article(tokens, a.title, a.tags, a.content)
        if score >= min_score:
            snippet = a.content if len(a.content) <= 220 else a.content[:217] + "..."
            results.append(
                SearchResult(id=a.id, title=a.title, category=a.category, snippet=snippet, score=score)
            )
    results.sort(key=lambda r: r.score, reverse=True)
    results = results[:limit]

    KB_SEARCHES.labels("sim" if results else "nao").inc()
    KB_SEARCH_SCORE.observe(results[0].score if results else 0.0)
    return results


@app.get("/articles/{article_id}", response_model=ArticleOut, tags=["artigos"])
def get_article(article_id: int, db: Session = Depends(get_db)):
    """Retorna o artigo e incrementa o contador de visualizações."""
    article = _get_or_404(db, article_id)
    article.views += 1
    db.commit()
    return ArticleOut.model_validate(article)


@app.post("/articles", response_model=ArticleOut, status_code=201, tags=["artigos"])
def create_article(data: ArticleIn, db: Session = Depends(get_db)):
    article = Article(**data.model_dump())
    db.add(article)
    db.commit()
    db.refresh(article)
    return ArticleOut.model_validate(article)


@app.put("/articles/{article_id}", response_model=ArticleOut, tags=["artigos"])
def update_article(article_id: int, data: ArticleIn, db: Session = Depends(get_db)):
    article = _get_or_404(db, article_id)
    for field, value in data.model_dump().items():
        setattr(article, field, value)
    db.commit()
    db.refresh(article)
    return ArticleOut.model_validate(article)


@app.delete("/articles/{article_id}", status_code=204, tags=["artigos"])
def delete_article(article_id: int, db: Session = Depends(get_db)):
    db.delete(_get_or_404(db, article_id))
    db.commit()


@app.post("/articles/{article_id}/feedback", response_model=ArticleOut, tags=["artigos"])
def article_feedback(article_id: int, data: Feedback, db: Session = Depends(get_db)):
    """Registra se o artigo ajudou ou não (indicador de qualidade do autoatendimento)."""
    article = _get_or_404(db, article_id)
    if data.helpful:
        article.helpful_yes += 1
    else:
        article.helpful_no += 1
    db.commit()
    KB_FEEDBACK.labels("sim" if data.helpful else "nao").inc()
    return ArticleOut.model_validate(article)
