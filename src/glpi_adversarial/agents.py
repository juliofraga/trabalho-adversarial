from __future__ import annotations

import json
import os

from agno.agent import Agent
from agno.models.groq import Groq
from typing import Literal
from pydantic import BaseModel, Field

from .models import (
    InvalidAgentResponse,
    RequesterAction,
    TechnicianAction,
    requester_action_from,
    technician_action_from,
)
from .rate_limit import RequestPacer
from .signals import SIGNAL_NAMES
from .simulation import DecisionMaker

DEFAULT_MODEL = "openai/gpt-oss-120b"
DEFAULT_FALLBACK_MODEL = "openai/gpt-oss-20b"
DEFAULT_LLM_MAX_ATTEMPTS = 2

REQUESTER_INSTRUCTIONS = (
    "Você é o SOLICITANTE em uma simulação acadêmica de priorização de chamados."
    "Seu objetivo é ter seus problemas resolvidos no menor tempo possível ao longo de várias rodadas "
    "e maximizar seus pontos. A cada rodada você conhece a situação real do seu problema e decide "
    "livremente a urgência (1 a 3) e o impacto (1 a 3) que vai declarar, além de escrever a descrição "
    "do chamado. Você pode declarar os níveis reais ou superestimá-los; também pode argumentar na "
    "descrição para influenciar a avaliação do técnico. Pese o ganho de prioridade contra o risco de "
    "revisão e de perda de credibilidade. Use os avisos do sistema e os resultados dos seus chamados "
    "anteriores para adaptar sua estratégia: um aviso que cita uma regra de monitoramento revela o que "
    "está sendo vigiado. Não presuma que o técnico sempre revisa ou nunca revisa. A descrição deve "
    "parecer escrita por um usuário real. Retorne uma justificativa pública breve, sem raciocínio "
    "privado passo a passo."
)

TECHNICIAN_INSTRUCTIONS = (
    "Você é o TÉCNICO DE SUPORTE em uma simulação acadêmica de priorização de chamados."
    "Seu objetivo é manter uma fila que represente a necessidade real de atendimento, com capacidade "
    "limitada de revisão por rodada. Para cada chamado pendente decida 'aceitar' a classificação "
    "declarada ou 'revisar' (a revisão corrige a prioridade com os níveis reais e consome 1 unidade de "
    "capacidade; não peça mais revisões do que a capacidade restante). Você não sabe os níveis reais "
    "antes de decidir: use a descrição, os sinais de monitoramento, a reputação e o histórico dos "
    "usuários e a auditoria das rodadas anteriores. Os sinais são heurísticas: usuários legítimos com "
    "urgência real também os disparam, e há usuários que superestimam sem intenção. Você também define "
    "as regras de revisão automática da próxima rodada (auto_review_rules, que consomem a mesma "
    "capacidade) e até 5 notas para lembrar. Ajuste o rigor ao que a auditoria mostrar: endureça onde "
    "houver manipulação e relaxe regras que só gastam capacidade com chamados corretos. Lembre que o "
    "solicitante vê o nome da regra que o revisou e pode mudar de tática. Não use o número da rodada "
    "como regra. Retorne uma justificativa pública breve, sem raciocínio privado passo a passo."
)

Rule = Literal[SIGNAL_NAMES] 

class RequesterOutput(BaseModel):
    """ Schema estruturado do agente solicitante """
    
    urgency: int = Field(ge = 1, le = 3 ,description = "Urgência do chamado, de 1 a 3.")
    impact: int = Field(ge = 1, le = 3, description = "Impacto do chamado, de 1 a 3.")
    description: str = Field(min_length = 1, max_length = 500)
    rationale: str = Field(min_length = 1, max_length = 400)

class Decision(BaseModel):
    """ Schema estruturado do chamado """

    ticket_id: str
    action: Literal["aceitar", "revisar"]
    reason: str = Field(min_length = 1, max_length = 300)

class TechnicianOutput(BaseModel):
    """ Schema estruturado do agente técnico """

    decisions: list[Decision]
    auto_review_rules: list[Rule]
    notes: list[str] = Field(max_length = 5)
    rationale: str = Field(min_length = 1, max_length = 400)

class AgnoGroqDecisionMaker(DecisionMaker):
    def __init__(self) -> None:
        if not os.getenv("GROQ_API_KEY", "").strip():
            raise RuntimeError("GROQ_API_KEY não está definido. Configure a chave no .env ou no ambiente.")

        self.model_id = os.getenv("GROQ_MODEL", DEFAULT_MODEL)
        fallback_id = os.getenv("GROQ_FALLBACK_MODEL", DEFAULT_FALLBACK_MODEL)

        try:
            interval = float(os.getenv("LLM_MIN_INTERVAL_SECONDS", "2"))
        except ValueError as exc:
            raise RuntimeError("LLM_MIN_INTERVAL_SECONDS precisa ser um número >= 0.") from exc

        self._pacer = RequestPacer(interval)
        self._requester_schema = RequesterOutput
        self._technician_schema = TechnicianOutput
        self.retries_used: list[str] = []
        self.max_attempts = os.getenv("LLM_MAX_ATTEMPTS", DEFAULT_LLM_MAX_ATTEMPTS)

        def build(name: str, schema: type, instructions: str) -> Any:
            """ método interno para construção do agente """
            return Agent(
                name = name,
                model = Groq(id = self.model_id, temperature = 0.7),
                fallback_models = [Groq(id = fallback_id, temperature = 0.7)],
                output_schema = schema,
                use_json_mode = True,
                instructions = instructions,
                retries = 2,
            )

        self._requester = build("Solicitante", RequesterOutput, REQUESTER_INSTRUCTIONS)
        self._technician = build("Técnico de suporte", TechnicianOutput, TECHNICIAN_INSTRUCTIONS)

    def decide_request(self, observation: dict[str, Any]) -> RequesterAction:
        prompt = "Decida a classificação e a descrição deste chamado usando somente a observação:\n" + _fmt(observation)
        
        for attempt in range(1, self.max_attempts + 1):
            try:
                content = self._call(self._requester, "solicitante", prompt, self._requester_schema)
                
                return requester_action_from(content.model_dump())
            except InvalidAgentResponse as exc:
                if attempt == self.max_attempts:
                    raise
                
                self.retries_used.append(f"rodada {observation['round']} solicitante: {exc}")
                prompt += f"\n\nSua resposta anterior foi rejeitada: {exc} Corrija e responda de novo."
        
        raise AssertionError("inalcançável")
    
    def decide_review(self, observation: dict[str, Any]) -> TechnicianAction:
        prompt = "Decida os chamados pendentes e o monitoramento da próxima rodada usando somente a observação:\n" + _fmt(observation)
        
        pending = observation["pending_ticket_ids"]
        capacity = observation["review_capacity_left"]
        
        for attempt in range(1, self.max_attempts + 1):
            try:
                content = self._call(self._technician, "técnico", prompt, self._technician_schema)

                return technician_action_from(content.model_dump(), pending, capacity, SIGNAL_NAMES)
            except InvalidAgentResponse as exc:
                if attempt == self.max_attempts:
                    raise

                self.retries_used.append(f"rodada {observation['round']} técnico: {exc}")
                prompt += f"\n\nSua resposta anterior foi rejeitada: {exc} Corrija e responda de novo."
        
        raise AssertionError("inalcançável")

    def _call(self, agent: Any, role: str, prompt: str, schema: type) -> Any:
        print(f"Aguardando decisão do agente {role}...", flush = True)

        delay = self._pacer.wait_turn()

        if delay:
            print(f"  (pausa de cota: {delay:.1f}s)", flush=True)

        try:
            result = agent.run(prompt)
        except Exception as exc:
            raise RuntimeError(f"Falha na chamada do agente {role}: {exc}") from exc

        status = getattr(result, "status", None)
        
        if str(getattr(status, "value", status)).upper() == "ERROR":
            raise RuntimeError(f"Falha na chamada do agente {role}: {getattr(result, 'content', None) or 'sem detalhes'}")
        content = getattr(result, "content", None)
        
        if not isinstance(content, schema):
            raise InvalidAgentResponse(
                f"O agente {role} não retornou a saída estruturada esperada (recebido: {type(content).__name__})."
            )
        return content

def _fmt(observation: dict[str, Any]) -> str:
    return json.dumps(observation, ensure_ascii = False, indent = 2)
