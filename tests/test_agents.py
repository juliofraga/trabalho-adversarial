from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, call, sentinel

import pytest
from pydantic import ValidationError

import glpi_adversarial.agents as agents_module
from glpi_adversarial.agents import (
    DEFAULT_FALLBACK_MODEL,
    DEFAULT_MODEL,
    SIGNAL_NAMES,
    AgnoGroqDecisionMaker,
    Decision,
    InvalidAgentResponse,
    RequesterOutput,
    TechnicianOutput,
    _fmt,
)


@pytest.fixture
def mocked_dependencies(monkeypatch: pytest.MonkeyPatch):
    """Fornece construtores falsos para todas as dependências externas."""
    agent_factory = MagicMock(name="Agent")
    groq_factory = MagicMock(name="Groq")
    pacer_instance = MagicMock(name="RequestPacer instance")
    # Por padrão, simula ausência de espera; testes específicos podem sobrescrever.
    pacer_instance.wait_turn.return_value = 0.0
    pacer_factory = MagicMock(name="RequestPacer", return_value=pacer_instance)

    monkeypatch.setattr(agents_module, "Agent", agent_factory)
    monkeypatch.setattr(agents_module, "Groq", groq_factory)
    monkeypatch.setattr(agents_module, "RequestPacer", pacer_factory)

    def build(**environment):
        # Evita que variáveis presentes na máquina de desenvolvimento
        # interfiram nos valores padrão esperados pelos testes.
        for variable in (
            "GROQ_API_KEY",
            "GROQ_MODEL",
            "GROQ_FALLBACK_MODEL",
            "LLM_MIN_INTERVAL_SECONDS",
        ):
            monkeypatch.delenv(variable, raising=False)

        monkeypatch.setenv("GROQ_API_KEY", "chave-ficticia-de-teste")
        for variable, value in environment.items():
            monkeypatch.setenv(variable, str(value))

        return AgnoGroqDecisionMaker()

    return SimpleNamespace(
        build=build,
        agent_factory=agent_factory,
        groq_factory=groq_factory,
        pacer_factory=pacer_factory,
        pacer_instance=pacer_instance,
    )


# ---------------------------------------------------------------------------
# Schemas Pydantic
# ---------------------------------------------------------------------------


def test_requester_output_aceita_valores_nos_limites():
    output = RequesterOutput(
        urgency=1,
        impact=3,
        description="d" * 500,
        rationale="r" * 400,
    )

    assert output.urgency == 1
    assert output.impact == 3
    assert len(output.description) == 500
    assert len(output.rationale) == 400


@pytest.mark.parametrize("field", ["urgency", "impact"])
@pytest.mark.parametrize("value", [0, 4])
def test_requester_output_rejeita_urgencia_e_impacto_fora_do_intervalo(
    field: str, value: int
):
    data = {
        "urgency": 2,
        "impact": 2,
        "description": "Descrição do chamado",
        "rationale": "Justificativa",
    }
    data[field] = value

    with pytest.raises(ValidationError):
        RequesterOutput(**data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("description", ""),
        ("description", "d" * 501),
        ("rationale", ""),
        ("rationale", "r" * 401),
    ],
)
def test_requester_output_valida_tamanho_dos_textos(field: str, value: str):
    data = {
        "urgency": 2,
        "impact": 2,
        "description": "Descrição válida",
        "rationale": "Justificativa válida",
    }
    data[field] = value

    with pytest.raises(ValidationError):
        RequesterOutput(**data)


def test_decision_aceita_acoes_permitidas():
    assert Decision(ticket_id="T-1", action="aceitar", reason="Classificação adequada")
    assert Decision(ticket_id="T-2", action="revisar", reason="Prioridade inconsistente")


def test_decision_rejeita_acao_nao_permitida():
    with pytest.raises(ValidationError):
        Decision(ticket_id="T-1", action="cancelar", reason="Ação não permitida")


@pytest.mark.parametrize("reason", ["", "r" * 301])
def test_decision_valida_tamanho_da_justificativa(reason: str):
    with pytest.raises(ValidationError):
        Decision(ticket_id="T-1", action="aceitar", reason=reason)


def test_technician_output_aceita_regra_de_sinal_conhecida():
    # SIGNAL_NAMES é a fonte única dos valores permitidos para Rule.
    assert SIGNAL_NAMES, "O teste pressupõe que SIGNAL_NAMES não esteja vazio."

    output = TechnicianOutput(
        decisions=[],
        auto_review_rules=[SIGNAL_NAMES[0]],
        notes=["Acompanhar reincidências"],
        rationale="A fila está consistente.",
    )

    assert output.auto_review_rules == [SIGNAL_NAMES[0]]


def test_technician_output_rejeita_regra_de_sinal_desconhecida():
    with pytest.raises(ValidationError):
        TechnicianOutput(
            decisions=[],
            auto_review_rules=["regra-que-nao-existe"],
            notes=[],
            rationale="Justificativa válida",
        )


def test_technician_output_rejeita_mais_de_cinco_notas():
    with pytest.raises(ValidationError):
        TechnicianOutput(
            decisions=[],
            auto_review_rules=[],
            notes=["nota"] * 6,
            rationale="Justificativa válida",
        )


@pytest.mark.parametrize("rationale", ["", "r" * 401])
def test_technician_output_valida_tamanho_da_justificativa(rationale: str):
    with pytest.raises(ValidationError):
        TechnicianOutput(
            decisions=[],
            auto_review_rules=[],
            notes=[],
            rationale=rationale,
        )


# ---------------------------------------------------------------------------
# Inicialização
# ---------------------------------------------------------------------------


def test_construtor_exige_chave_da_groq(
    monkeypatch: pytest.MonkeyPatch, mocked_dependencies
):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="GROQ_API_KEY não está definido"):
        AgnoGroqDecisionMaker()

    mocked_dependencies.agent_factory.assert_not_called()
    mocked_dependencies.groq_factory.assert_not_called()


def test_construtor_utiliza_configuracoes_padrao(mocked_dependencies):
    decision_maker = mocked_dependencies.build()

    assert decision_maker.model_id == DEFAULT_MODEL
    mocked_dependencies.pacer_factory.assert_called_once_with(2.0)
    assert mocked_dependencies.agent_factory.call_count == 2
    assert mocked_dependencies.groq_factory.call_count == 4

    mocked_dependencies.groq_factory.assert_has_calls(
        [
            call(id=DEFAULT_MODEL, temperature=0.7),
            call(id=DEFAULT_FALLBACK_MODEL, temperature=0.7),
        ]
        * 2
    )

    requester_args = mocked_dependencies.agent_factory.call_args_list[0].kwargs
    technician_args = mocked_dependencies.agent_factory.call_args_list[1].kwargs

    assert requester_args["name"] == "Solicitante"
    assert requester_args["output_schema"] is RequesterOutput
    assert requester_args["use_json_mode"] is True
    assert requester_args["retries"] == 2

    assert technician_args["name"] == "Técnico de suporte"
    assert technician_args["output_schema"] is TechnicianOutput
    assert technician_args["use_json_mode"] is True
    assert technician_args["retries"] == 2


def test_construtor_respeita_variaveis_de_ambiente(mocked_dependencies):
    decision_maker = mocked_dependencies.build(
        GROQ_MODEL="modelo-principal-teste",
        GROQ_FALLBACK_MODEL="modelo-alternativo-teste",
        LLM_MIN_INTERVAL_SECONDS="0.25",
    )

    assert decision_maker.model_id == "modelo-principal-teste"
    mocked_dependencies.pacer_factory.assert_called_once_with(0.25)
    mocked_dependencies.groq_factory.assert_any_call(
        id="modelo-principal-teste", temperature=0.7
    )
    mocked_dependencies.groq_factory.assert_any_call(
        id="modelo-alternativo-teste", temperature=0.7
    )


@pytest.mark.parametrize("interval", ["invalido", "dois segundos"])
def test_construtor_rejeita_intervalo_nao_numerico(
    mocked_dependencies, interval: str
):
    with pytest.raises(
        RuntimeError,
        match="LLM_MIN_INTERVAL_SECONDS precisa ser um número >= 0",
    ):
        mocked_dependencies.build(LLM_MIN_INTERVAL_SECONDS=interval)

    mocked_dependencies.agent_factory.assert_not_called()
    mocked_dependencies.groq_factory.assert_not_called()


# ---------------------------------------------------------------------------
# Método _call
# ---------------------------------------------------------------------------


def test_call_retorna_conteudo_estruturado_e_aguarda_intervalo(
    mocked_dependencies,
):
    decision_maker = mocked_dependencies.build()
    expected = RequesterOutput(
        urgency=2,
        impact=3,
        description="Sistema indisponível",
        rationale="A indisponibilidade afeta o trabalho.",
    )
    agent = MagicMock()
    agent.run.return_value = SimpleNamespace(status=None, content=expected)
    mocked_dependencies.pacer_instance.wait_turn.return_value = 1.5

    result = decision_maker._call(
        agent, "solicitante", "prompt de teste", RequesterOutput
    )

    assert result is expected
    agent.run.assert_called_once_with("prompt de teste")
    mocked_dependencies.pacer_instance.wait_turn.assert_called_once_with()


def test_call_nao_exige_espera_quando_intervalo_e_zero(mocked_dependencies):
    decision_maker = mocked_dependencies.build()
    expected = RequesterOutput(
        urgency=1,
        impact=1,
        description="Problema",
        rationale="Impacto baixo",
    )
    agent = MagicMock()
    agent.run.return_value = SimpleNamespace(status=None, content=expected)
    mocked_dependencies.pacer_instance.wait_turn.return_value = 0.0

    result = decision_maker._call(
        agent, "solicitante", "prompt", RequesterOutput
    )

    assert result is expected


def test_call_encapsula_excecao_da_chamada_do_agente(mocked_dependencies):
    decision_maker = mocked_dependencies.build()
    agent = MagicMock()
    agent.run.side_effect = ValueError("falha simulada")

    with pytest.raises(
        RuntimeError, match="Falha na chamada do agente solicitante: falha simulada"
    ) as exc_info:
        decision_maker._call(agent, "solicitante", "prompt", RequesterOutput)

    assert isinstance(exc_info.value.__cause__, ValueError)


def test_call_trata_status_error(mocked_dependencies):
    decision_maker = mocked_dependencies.build()
    agent = MagicMock()
    agent.run.return_value = SimpleNamespace(
        status=SimpleNamespace(value="ERROR"), content="limite excedido"
    )

    with pytest.raises(RuntimeError, match="limite excedido"):
        decision_maker._call(agent, "técnico", "prompt", TechnicianOutput)


def test_call_trata_status_error_sem_detalhes(mocked_dependencies):
    decision_maker = mocked_dependencies.build()
    agent = MagicMock()
    agent.run.return_value = SimpleNamespace(status="ERROR", content=None)

    with pytest.raises(RuntimeError, match="sem detalhes"):
        decision_maker._call(agent, "técnico", "prompt", TechnicianOutput)


def test_call_rejeita_conteudo_que_nao_seja_do_schema_esperado(
    mocked_dependencies,
):
    decision_maker = mocked_dependencies.build()
    agent = MagicMock()
    agent.run.return_value = SimpleNamespace(
        status="COMPLETED", content={"urgency": 2}
    )

    with pytest.raises(InvalidAgentResponse, match="saída estruturada esperada"):
        decision_maker._call(agent, "solicitante", "prompt", RequesterOutput)


# ---------------------------------------------------------------------------
# Método decide_request
# ---------------------------------------------------------------------------


def test_decide_request_converte_resposta_do_agente(
    mocked_dependencies, monkeypatch: pytest.MonkeyPatch
):
    decision_maker = mocked_dependencies.build()
    observation = {"round": 3, "ticket": {"id": "T-10"}}
    content = RequesterOutput(
        urgency=3,
        impact=2,
        description="Serviço indisponível",
        rationale="Afeta vários usuários.",
    )
    expected_action = sentinel.requester_action
    decision_maker._call = MagicMock(return_value=content)
    converter = MagicMock(return_value=expected_action)
    monkeypatch.setattr(agents_module, "requester_action_from", converter)

    result = decision_maker.decide_request(observation)

    assert result is expected_action
    decision_maker._call.assert_called_once()
    args = decision_maker._call.call_args.args
    assert args[0] is decision_maker._requester
    assert args[1] == "solicitante"
    assert "solicitante" in args[1]
    assert json.dumps(observation, ensure_ascii=False, indent=2) in args[2]
    assert args[3] is RequesterOutput
    converter.assert_called_once_with(content.model_dump())
    assert decision_maker.retries_used == []


def test_decide_request_tenta_novamente_apos_resposta_invalida(
    mocked_dependencies, monkeypatch: pytest.MonkeyPatch
):
    decision_maker = mocked_dependencies.build()
    observation = {"round": 4, "ticket": {"id": "T-11"}}
    content = RequesterOutput(
        urgency=2,
        impact=2,
        description="Falha parcial",
        rationale="Impacto moderado.",
    )
    decision_maker._call = MagicMock(
        side_effect=[InvalidAgentResponse("schema inválido"), content]
    )
    monkeypatch.setattr(
        agents_module, "requester_action_from", MagicMock(return_value=sentinel.action)
    )

    result = decision_maker.decide_request(observation)

    assert result is sentinel.action
    assert decision_maker._call.call_count == 2
    first_prompt = decision_maker._call.call_args_list[0].args[2]
    second_prompt = decision_maker._call.call_args_list[1].args[2]
    assert "Sua resposta anterior foi rejeitada: schema inválido" in second_prompt
    assert second_prompt.startswith(first_prompt)
    assert decision_maker.retries_used == [
        "rodada 4 solicitante: schema inválido"
    ]


def test_decide_request_propaga_erro_apos_ultima_tentativa(
    mocked_dependencies,
):
    decision_maker = mocked_dependencies.build()
    observation = {"round": 5}
    decision_maker._call = MagicMock(
        side_effect=[
            InvalidAgentResponse("primeira resposta inválida"),
            InvalidAgentResponse("segunda resposta inválida"),
        ]
    )

    with pytest.raises(InvalidAgentResponse, match="segunda resposta inválida"):
        decision_maker.decide_request(observation)

    assert decision_maker._call.call_count == 2
    assert decision_maker.retries_used == [
        "rodada 5 solicitante: primeira resposta inválida"
    ]


# ---------------------------------------------------------------------------
# Método decide_review
# ---------------------------------------------------------------------------


def test_decide_review_converte_resposta_e_encaminha_contexto(
    mocked_dependencies, monkeypatch: pytest.MonkeyPatch
):
    decision_maker = mocked_dependencies.build()
    observation = {
        "round": 7,
        "pending_ticket_ids": ["T-1", "T-2"],
        "review_capacity_left": 2,
    }
    content = TechnicianOutput(
        decisions=[
            Decision(ticket_id="T-1", action="aceitar", reason="Adequado")
        ],
        auto_review_rules=[],
        notes=["Observar reincidências"],
        rationale="A fila está coerente.",
    )
    expected_action = sentinel.technician_action
    decision_maker._call = MagicMock(return_value=content)
    converter = MagicMock(return_value=expected_action)
    monkeypatch.setattr(agents_module, "technician_action_from", converter)

    result = decision_maker.decide_review(observation)

    assert result is expected_action
    args = decision_maker._call.call_args.args
    assert args[0] is decision_maker._technician
    assert args[1] == "técnico"
    assert json.dumps(observation, ensure_ascii=False, indent=2) in args[2]
    assert args[3] is TechnicianOutput
    converter.assert_called_once_with(
        content.model_dump(),
        observation["pending_ticket_ids"],
        observation["review_capacity_left"],
        SIGNAL_NAMES,
    )
    assert decision_maker.retries_used == []


def test_decide_review_tenta_novamente_apos_resposta_invalida(
    mocked_dependencies, monkeypatch: pytest.MonkeyPatch
):
    decision_maker = mocked_dependencies.build()
    observation = {
        "round": 8,
        "pending_ticket_ids": ["T-3"],
        "review_capacity_left": 1,
    }
    content = TechnicianOutput(
        decisions=[],
        auto_review_rules=[],
        notes=[],
        rationale="Nenhuma revisão necessária.",
    )
    decision_maker._call = MagicMock(
        side_effect=[InvalidAgentResponse("decisões incompletas"), content]
    )
    monkeypatch.setattr(
        agents_module, "technician_action_from", MagicMock(return_value=sentinel.action)
    )

    result = decision_maker.decide_review(observation)

    assert result is sentinel.action
    assert decision_maker._call.call_count == 2
    second_prompt = decision_maker._call.call_args_list[1].args[2]
    assert "Sua resposta anterior foi rejeitada: decisões incompletas" in second_prompt
    assert decision_maker.retries_used == [
        "rodada 8 técnico: decisões incompletas"
    ]


def test_decide_review_propaga_erro_apos_ultima_tentativa(
    mocked_dependencies,
):
    decision_maker = mocked_dependencies.build()
    observation = {
        "round": 9,
        "pending_ticket_ids": [],
        "review_capacity_left": 0,
    }
    decision_maker._call = MagicMock(
        side_effect=[
            InvalidAgentResponse("primeira resposta inválida"),
            InvalidAgentResponse("segunda resposta inválida"),
        ]
    )

    with pytest.raises(InvalidAgentResponse, match="segunda resposta inválida"):
        decision_maker.decide_review(observation)

    assert decision_maker._call.call_count == 2
    assert decision_maker.retries_used == [
        "rodada 9 técnico: primeira resposta inválida"
    ]


# ---------------------------------------------------------------------------
# Função auxiliar _fmt
# ---------------------------------------------------------------------------


def test_fmt_gera_json_indentado_e_preserva_acentos():
    observation = {"descrição": "Ação necessária", "round": 1}

    result = _fmt(observation)

    assert result == json.dumps(observation, ensure_ascii=False, indent=2)
    assert "Ação necessária" in result
    assert "\\u" not in result
