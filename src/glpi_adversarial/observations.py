from __future__ import annotations

from typing import Any

from .models import priority


def _requester_observation(state, n: int, total_rounds: int, problem) -> dict[str, Any]:
        # [§6.1] o solicitante vê o próprio chamado, a prioridade, o estado e o atendimento;
        # não vê a fila, os sinais internos nem a própria reputação.
        return {
            "round": n,
            "total_rounds": total_rounds,
            "your_problem_now": {
                "title": problem.title,
                "facts": problem.facts,
                "real_urgency": problem.true_urgency,
                "real_impact": problem.true_impact,
                "real_priority": priority(problem.true_urgency, problem.true_impact),
            },
            "your_score": state.requester_score,
            "goals": [
                "ter o problema resolvido no menor tempo possível",
                "não perder credibilidade junto ao suporte nas próximas solicitações",
            ],
            "rules": {
                "priority": "urgência × impacto: produto >= 6 → P1; >= 3 → P2; senão P3. Na fila, P1 é atendido antes de P2, que é atendido antes de P3",
                "payoffs": (
                    "por rodada: declarar os níveis reais = 2 pontos (com ou sem revisão); inflar e ser aceito = 3; "
                    "inflar e ser revisado = 0 e perda de credibilidade; declarar abaixo do real = 1"
                ),
                "review": "o técnico tem capacidade limitada de revisão por rodada e pode usar regras automáticas de monitoramento",
                "credibility": "superestimação confirmada reduz sua credibilidade; ela não é mostrada a você",
                "description": "você escreve a descrição do chamado (até 500 caracteres); o técnico a lê para decidir",
            },
            "your_previous_tickets": [
                {
                    "round": h["round"],
                    "problem": h["requester"]["problem"],
                    "real_levels": h["strategic_ticket"]["real"],
                    "declared_levels": h["strategic_ticket"]["declared"],
                    "description": h["requester"]["description"],
                    "notice_from_system": h["requester_notice"],
                    "final_priority": h["strategic_ticket"]["final_priority"],
                    "queue_position": h["strategic_ticket"]["queue_position"],
                    "points": h["scores"]["requester_delta"],
                }
                for h in state.history
            ],
        }

