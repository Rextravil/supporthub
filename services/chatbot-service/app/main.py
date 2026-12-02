"""chatbot-service: chat ao vivo com bot de primeiro atendimento.

Fluxo de uma mensagem (``POST /chat``):
1. Recupera a sessão da conversa no Redis (o serviço é *stateless*: qualquer
   réplica pode atender qualquer mensagem, o que permite escalar com HPA).
2. Detecta a intenção da mensagem (``bot.detect_intent``).
3. Se for uma pergunta, consulta o **kb-service** (``GET /search``).
   * Achou artigo relevante -> responde com ele.
   * Não achou -> oferece abrir um chamado.
4. Se o cliente pedir um humano ou aceitar a oferta, chama o
   **ticket-service** (``POST /tickets``) com o histórico da conversa.
5. Salva a sessão de volta no Redis (expira após 30 min sem uso).
"""
from __future__ import annotations

import json
import logging
import os
import uuid
from contextlib import asynccontextmanager

import httpx
import redis.asyncio as aioredis
from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from prometheus_client import Counter
from pydantic import BaseModel, Field

from .bot import build_subject, detect_intent, format_transcript
from .observability import PrometheusMiddleware, metrics_response, setup_logging

setup_logging()
logger = logging.getLogger("chatbot-service")

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
KB_SERVICE_URL = os.getenv("KB_SERVICE_URL", "http://kb-service:8000")
TICKET_SERVICE_URL = os.getenv("TICKET_SERVICE_URL", "http://ticket-service:8000")
ANSWER_THRESHOLD = float(os.getenv("ANSWER_THRESHOLD", "0.5"))
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "1800"))
MAX_HISTORY = 30

# ---------------- Métricas de negócio ----------------
CHAT_MESSAGES = Counter("helpdesk_chat_messages_total", "Mensagens recebidas no chat", ["intent"])
CHAT_OUTCOMES = Counter(
    "helpdesk_chat_outcomes_total",
    "Resultado de cada pergunta: respondida pelo bot, escalada para humano, sem resposta",
    ["outcome"],
)
UPSTREAM_ERRORS = Counter(
    "helpdesk_chat_upstream_errors_total", "Falhas ao chamar outros serviços", ["service"]
)


class ChatIn(BaseModel):
    session_id: str | None = Field(default=None, max_length=64)
    message: str = Field(min_length=1, max_length=2000)
    customer_name: str | None = Field(default=None, max_length=120)
    customer_email: str | None = Field(default=None, max_length=200)


class ChatOut(BaseModel):
    session_id: str
    reply: str
    intent: str
    articles: list[dict] = []
    ticket_id: int | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Cria clientes HTTP e Redis reutilizáveis (pool de conexões)."""
    app.state.redis = aioredis.from_url(REDIS_URL, decode_responses=True)
    app.state.http = httpx.AsyncClient(timeout=httpx.Timeout(3.0))
    yield
    await app.state.http.aclose()
    await app.state.redis.aclose()


app = FastAPI(
    title="SupportHub - Chatbot Service",
    description="Chat ao vivo com bot que responde usando a base de conhecimento.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(PrometheusMiddleware)


# ---------------- Endpoints operacionais ----------------
@app.get("/health", tags=["ops"])
async def health() -> dict:
    return {"status": "ok"}


@app.get("/ready", tags=["ops"])
async def ready():
    try:
        ok = bool(await app.state.redis.ping())
    except Exception:  # noqa: BLE001
        ok = False
    return JSONResponse(
        status_code=status.HTTP_200_OK if ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"ready": ok, "checks": {"redis": ok}},
    )


@app.get("/metrics", tags=["ops"])
async def metrics():
    return metrics_response()


# ---------------- Sessão (Redis) ----------------
def _session_key(session_id: str) -> str:
    return f"helpdesk:chat:{session_id}"


async def load_session(session_id: str) -> dict:
    raw = await app.state.redis.get(_session_key(session_id))
    if raw:
        return json.loads(raw)
    return {"history": [], "pending_question": None, "customer_name": None, "customer_email": None}


async def save_session(session_id: str, session: dict) -> None:
    session["history"] = session["history"][-MAX_HISTORY:]
    await app.state.redis.set(
        _session_key(session_id), json.dumps(session, ensure_ascii=False), ex=SESSION_TTL_SECONDS
    )


# ---------------- Chamadas a outros microsserviços ----------------
async def search_kb(question: str) -> list[dict]:
    """Consulta o kb-service. Em caso de falha, devolve lista vazia (degradação suave)."""
    try:
        resp = await app.state.http.get(
            f"{KB_SERVICE_URL}/search", params={"q": question, "limit": 3}
        )
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as exc:
        UPSTREAM_ERRORS.labels("kb-service").inc()
        logger.warning("Falha ao consultar kb-service: %s", exc)
        return []


async def open_ticket(session: dict, question: str) -> int | None:
    """Abre um chamado no ticket-service com o histórico da conversa."""
    payload = {
        "subject": build_subject(question),
        "description": "Chamado aberto pelo chatbot.\n\nHistórico da conversa:\n"
        + format_transcript(session["history"]),
        "customer_name": session.get("customer_name") or "Visitante do chat",
        "customer_email": session.get("customer_email") or "visitante@chat.supporthub.local",
        "channel": "chat",
    }
    try:
        resp = await app.state.http.post(f"{TICKET_SERVICE_URL}/tickets", json=payload)
        resp.raise_for_status()
        return int(resp.json()["id"])
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        UPSTREAM_ERRORS.labels("ticket-service").inc()
        logger.error("Falha ao abrir chamado: %s", exc)
        return None


# ---------------- Conversa ----------------
@app.post("/chat", response_model=ChatOut, tags=["chat"])
async def chat(data: ChatIn) -> ChatOut:
    """Recebe uma mensagem do cliente e devolve a resposta do bot."""
    session_id = data.session_id or uuid.uuid4().hex
    session = await load_session(session_id)
    if data.customer_name:
        session["customer_name"] = data.customer_name
    if data.customer_email:
        session["customer_email"] = data.customer_email

    session["history"].append({"from": "user", "text": data.message})
    intent = detect_intent(data.message, awaiting_confirmation=bool(session["pending_question"]))
    CHAT_MESSAGES.labels(intent).inc()

    articles: list[dict] = []
    ticket_id: int | None = None

    if intent == "greeting":
        reply = "Olá! Sou o assistente virtual do SupportHub. Em que posso ajudar?"

    elif intent == "thanks":
        reply = "Que bom que pude ajudar! Se precisar de algo mais, é só chamar."
        session["pending_question"] = None

    elif intent == "deny":
        reply = "Tudo bem! Se mudar de ideia, é só digitar 'falar com atendente'."
        session["pending_question"] = None

    elif intent in ("human", "confirm"):
        question = session["pending_question"] or data.message
        ticket_id = await open_ticket(session, question)
        session["pending_question"] = None
        if ticket_id:
            CHAT_OUTCOMES.labels("escalado").inc()
            reply = (
                f"Pronto! Abri o chamado #{ticket_id} e um atendente vai falar com você em breve. "
                "Você também receberá as atualizações por e-mail."
            )
        else:
            reply = "Desculpe, não consegui abrir o chamado agora. Tente novamente em instantes."

    else:  # question
        articles = await search_kb(data.message)
        best = articles[0] if articles else None
        if best and best["score"] >= ANSWER_THRESHOLD:
            CHAT_OUTCOMES.labels("respondido_bot").inc()
            session["pending_question"] = None
            reply = (
                f"Encontrei este artigo: **{best['title']}**\n\n{best['snippet']}\n\n"
                "Isso resolveu? Se não, digite 'falar com atendente'."
            )
        else:
            CHAT_OUTCOMES.labels("sem_resposta").inc()
            session["pending_question"] = data.message
            reply = (
                "Não encontrei uma resposta para isso na nossa base. "
                "Quer que eu abra um chamado para um atendente? (sim/não)"
            )

    session["history"].append({"from": "bot", "text": reply})
    await save_session(session_id, session)
    return ChatOut(
        session_id=session_id, reply=reply, intent=intent, articles=articles, ticket_id=ticket_id
    )
