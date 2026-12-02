"""Testes unitários das regras de automação (rodam sem banco nem Redis)."""
from app.automation import classify_priority, normalize, parse_agents, pick_agent


def test_normalize_remove_acentos():
    assert normalize("Não Funciona") == "nao funciona"


def test_prioridade_urgente_vence_alta():
    assert classify_priority("Sistema fora do ar", "erro 500 em tudo") == "urgente"


def test_prioridade_alta():
    assert classify_priority("Botão não funciona", "Clico e nada acontece") == "alta"


def test_prioridade_baixa():
    assert classify_priority("Dúvida", "Como faço para mudar meu e-mail?") == "baixa"


def test_prioridade_padrao_media():
    assert classify_priority("Mudar plano", "Quero o plano anual") == "media"


def test_parse_agents_ignora_espacos_e_vazios():
    assert parse_agents(" Ana, Bruno ,,Carla ") == ["Ana", "Bruno", "Carla"]


def test_round_robin():
    agents = ["Ana", "Bruno", "Carla"]
    assert [pick_agent(agents, i) for i in range(1, 7)] == [
        "Ana", "Bruno", "Carla", "Ana", "Bruno", "Carla"
    ]


def test_round_robin_sem_agentes():
    assert pick_agent([], 1) is None
