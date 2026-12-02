"""Busca simples por relevância na base de conhecimento (funções puras).

Algoritmo (propositalmente simples e explicável na apresentação):
1. Normaliza o texto (minúsculas, sem acentos) e remove *stopwords*.
2. Para cada palavra da pergunta:
   * vale 1.0 se aparece no título ou nas tags do artigo;
   * vale 0.6 se aparece só no conteúdo;
   * vale 0.0 caso contrário.
3. ``score`` = média desses valores -> número entre 0 e 1.

O chatbot usa esse score para decidir se responde sozinho ou se oferece
abrir um chamado. Em produção poderíamos trocar por full-text search do
PostgreSQL ou embeddings de IA sem mudar a interface do serviço.
"""
from __future__ import annotations

import re
import unicodedata

STOPWORDS = {
    "a", "o", "as", "os", "um", "uma", "de", "da", "do", "das", "dos", "e", "em",
    "no", "na", "nos", "nas", "para", "pra", "por", "com", "como", "que", "qual",
    "eu", "meu", "minha", "me", "se", "ao", "faco", "fazer", "posso", "consigo",
    "quero", "preciso", "gostaria", "voce", "voces", "oi", "ola", "ajuda", "sobre",
    "e", "ou", "nao", "sim", "esta", "estou", "tem", "ter", "isso", "esse", "essa",
}


def normalize(text: str) -> str:
    """Minúsculas e sem acentos."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def tokenize(text: str) -> list[str]:
    """Quebra o texto em palavras relevantes (sem stopwords e sem duplicatas)."""
    words = re.findall(r"[a-z0-9]+", normalize(text))
    seen: list[str] = []
    for w in words:
        if len(w) > 1 and w not in STOPWORDS and w not in seen:
            seen.append(w)
    return seen


def _common_prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def _similar(a: str, b: str) -> bool:
    """'Radical' parecido: cancelo~cancelar, senha~senhas, exportar~exportacao.

    Duas palavras casam se compartilham um prefixo de pelo menos
    ``max(4, menor_tamanho - 2)`` letras (um *stemming* bem simples).
    """
    if a == b:
        return True
    shorter = min(len(a), len(b))
    return shorter >= 4 and _common_prefix(a, b) >= max(4, shorter - 2)


def _matches(token: str, words: set[str]) -> bool:
    """True se a palavra da pergunta aparece (ou tem radical parecido) no conjunto."""
    return token in words or any(_similar(token, w) for w in words)


def score_article(query_tokens: list[str], title: str, tags: str, content: str) -> float:
    """Calcula a relevância (0 a 1) de um artigo para os tokens da pergunta."""
    if not query_tokens:
        return 0.0
    strong = set(tokenize(f"{title} {tags.replace(',', ' ')}"))
    weak = set(tokenize(content))
    total = 0.0
    for token in query_tokens:
        if _matches(token, strong):
            total += 1.0
        elif _matches(token, weak):
            total += 0.6
    return round(total / len(query_tokens), 3)
