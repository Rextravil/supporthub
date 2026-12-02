"""Testes unitários da lógica do chatbot (rodam sem Redis nem HTTP)."""
from app.bot import build_subject, detect_intent, format_transcript, normalize


def test_normalize():
    assert normalize("  Olá, tudo bem?! ") == "ola tudo bem"


def test_saudacao():
    assert detect_intent("Bom dia!", awaiting_confirmation=False) == "greeting"


def test_pergunta_com_saudacao_continua_pergunta():
    assert detect_intent("oi, esqueci minha senha", awaiting_confirmation=False) == "question"


def test_pedir_humano():
    assert detect_intent("quero falar com um atendente", awaiting_confirmation=False) == "human"


def test_confirmacao_so_vale_quando_aguardando():
    assert detect_intent("sim", awaiting_confirmation=True) == "confirm"
    assert detect_intent("sim", awaiting_confirmation=False) == "question"


def test_negacao():
    assert detect_intent("Não, obrigado", awaiting_confirmation=True) == "deny"


def test_agradecimento():
    assert detect_intent("Obrigado, resolveu!", awaiting_confirmation=False) == "thanks"


def test_transcript():
    history = [{"from": "user", "text": "oi"}, {"from": "bot", "text": "olá"}]
    assert format_transcript(history) == "[Cliente] oi\n[Bot] olá"


def test_subject_truncado():
    assert len(build_subject("x" * 200)) == 80
    assert build_subject("a") == "Atendimento via chat"
