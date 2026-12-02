"""Testes unitários do algoritmo de busca (rodam sem banco)."""
from app.search import score_article, tokenize


def test_tokenize_remove_stopwords_e_acentos():
    assert tokenize("Como eu faço para redefinir a minha senha?") == ["redefinir", "senha"]


def test_score_maximo_quando_tudo_no_titulo():
    tokens = tokenize("redefinir senha")
    assert score_article(tokens, "Como redefinir minha senha", "", "texto qualquer") == 1.0


def test_score_parcial_no_conteudo():
    tokens = tokenize("spam")
    assert score_article(tokens, "Titulo", "", "verifique a caixa de spam") == 0.6


def test_score_zero_sem_relacao():
    tokens = tokenize("pizza")
    assert score_article(tokens, "Redefinir senha", "login", "clique no link") == 0.0


def test_plural_casa_por_prefixo():
    tokens = tokenize("senhas")
    assert score_article(tokens, "Redefinir senha", "", "") == 1.0


def test_verbo_conjugado_casa_pelo_radical():
    tokens = tokenize("como cancelo a assinatura")
    assert score_article(tokens, "Como cancelar minha assinatura", "", "") == 1.0


def test_palavras_curtas_diferentes_nao_casam():
    tokens = tokenize("api")
    assert score_article(tokens, "App", "", "") == 0.0


def test_pergunta_vazia():
    assert score_article([], "x", "", "") == 0.0
