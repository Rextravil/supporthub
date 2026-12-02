"""Regras de automação do help desk (funções puras, fáceis de testar).

* ``classify_priority``: triagem automática da prioridade pelo texto.
* ``pick_agent``: distribuição de chamados entre agentes (round-robin).
"""
from __future__ import annotations

import unicodedata

URGENT_KEYWORDS = (
    "urgente", "parado", "fora do ar", "caiu", "nao consigo acessar",
    "pagamento recusado", "cobranca indevida", "cobrado duas vezes", "vazamento",
)
HIGH_KEYWORDS = (
    "erro", "falha", "bug", "nao funciona", "travou", "travando", "lento", "quebrado",
)
LOW_KEYWORDS = (
    "duvida", "sugestao", "elogio", "como faco", "gostaria de saber", "informacao",
)


def normalize(text: str) -> str:
    """Minúsculas e sem acentos: 'Não Funciona' -> 'nao funciona'."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def classify_priority(subject: str, description: str) -> str:
    """Define a prioridade de um chamado a partir de palavras-chave.

    A ordem importa: se houver termo urgente, ele vence qualquer outro.
    """
    text = normalize(f"{subject} {description}")
    if any(k in text for k in URGENT_KEYWORDS):
        return "urgente"
    if any(k in text for k in HIGH_KEYWORDS):
        return "alta"
    if any(k in text for k in LOW_KEYWORDS):
        return "baixa"
    return "media"


def parse_agents(raw: str) -> list[str]:
    """Converte 'Ana, Bruno ,Carla' em ['Ana', 'Bruno', 'Carla']."""
    return [name.strip() for name in raw.split(",") if name.strip()]


def pick_agent(agents: list[str], counter: int) -> str | None:
    """Escolhe o agente da vez (round-robin).

    ``counter`` vem de um ``INCR`` no Redis, compartilhado entre todas as
    réplicas do serviço — assim a distribuição continua justa mesmo com o
    Kubernetes rodando várias cópias do pod.
    """
    if not agents:
        return None
    return agents[(counter - 1) % len(agents)]
