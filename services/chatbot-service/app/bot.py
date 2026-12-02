"""Lógica de conversa do chatbot (funções puras, sem I/O, fáceis de testar).

O bot é baseado em regras + busca na base de conhecimento:

* ``greeting``  -> saudação
* ``thanks``    -> agradecimento / problema resolvido
* ``human``     -> cliente pediu um atendente -> abre chamado com o histórico
* ``confirm``   -> respondeu "sim" à oferta de abrir chamado
* ``deny``      -> respondeu "não" à oferta de abrir chamado
* ``question``  -> qualquer outra coisa: busca um artigo que responda

Num produto real, ``question`` poderia ser enviado a um modelo de IA; a
arquitetura (bot -> kb-service -> ticket-service) continuaria a mesma.
"""
from __future__ import annotations

import unicodedata

GREETINGS = {
    "oi", "ola", "bom dia", "boa tarde", "boa noite", "e ai", "eai", "hello", "hi", "opa",
    "oi tudo bem", "ola tudo bem", "tudo bem",
}
HUMAN_KEYWORDS = (
    "atendente", "humano", "falar com alguem", "falar com uma pessoa", "pessoa real",
    "abrir chamado", "abrir um chamado", "abrir ticket", "abrir um ticket", "suporte humano",
)
YES_WORDS = {"sim", "s", "quero", "pode", "pode abrir", "ok", "claro", "isso", "por favor", "yes"}
NO_WORDS = {"nao", "n", "nao precisa", "nao obrigado", "agora nao", "no"}
THANKS_PREFIXES = ("obrigad", "valeu", "resolveu", "resolvido", "ajudou", "perfeito", "show")


def normalize(text: str) -> str:
    """Minúsculas, sem acentos, sem pontuação nas pontas e espaços colapsados."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(plain.replace(",", " ").split()).strip(" !?.;:")


def detect_intent(message: str, awaiting_confirmation: bool) -> str:
    """Classifica a mensagem do cliente em uma intenção.

    ``awaiting_confirmation`` indica que a última resposta do bot foi
    "quer que eu abra um chamado?"; nesse caso "sim"/"não" têm significado.
    """
    text = normalize(message)
    if not text:
        return "question"

    if awaiting_confirmation:
        if text in YES_WORDS or text.startswith("sim "):
            return "confirm"
        if text in NO_WORDS or text.startswith("nao "):
            return "deny"

    if any(k in text for k in HUMAN_KEYWORDS):
        return "human"
    if text in GREETINGS:
        return "greeting"
    if text.startswith(THANKS_PREFIXES) and len(text.split()) <= 5:
        return "thanks"
    return "question"


def format_transcript(history: list[dict]) -> str:
    """Converte o histórico da conversa em texto para a descrição do chamado."""
    lines = []
    for item in history:
        who = "Cliente" if item.get("from") == "user" else "Bot"
        lines.append(f"[{who}] {item.get('text', '')}")
    return "\n".join(lines)


def build_subject(question: str, max_len: int = 80) -> str:
    """Gera o assunto do chamado a partir da pergunta do cliente."""
    question = " ".join(question.split())
    if len(question) < 3:
        return "Atendimento via chat"
    return question if len(question) <= max_len else question[: max_len - 3] + "..."
