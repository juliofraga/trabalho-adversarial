from __future__ import annotations

from typing import Any

from .models import is_overclassified, priority
from .signals import SIGNAL_DESCRIPTIONS, SIGNAL_NAMES, fired


def requester_observation(state, n: int, total_rounds: int, problem) -> dict[str, Any]:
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

def technician_observation(state, n, total_rounds, review_capacity, tickets, signals,
                           auto_reviewed, auto_skipped, capacity_left,
                           initial_reputation) -> dict[str, Any]:
        # [§6.2] o técnico vê descrição, níveis declarados, prioridade, usuário e histórico.
        # Os níveis REAIS da rodada atual são omitidos; após o atendimento, aparecem na auditoria.
        users = sorted({t.user_id for t in tickets})
        return {
            "round": n,
            "total_rounds": total_rounds,
            "your_score": state.technician_score,
            "review_capacity_per_round": review_capacity,
            "review_capacity_left": capacity_left,
            "queue": [
                {
                    "ticket_id": t.ticket_id,
                    "user_id": t.user_id,
                    "description": t.description,
                    "declared_urgency": t.declared_urgency,
                    "declared_impact": t.declared_impact,
                    "declared_priority": t.declared_priority,
                    "signals": fired(signals[t.ticket_id]),
                    "status": (
                        f"já revisado por regra automática ({', '.join(auto_reviewed[t.ticket_id])})"
                        if t.ticket_id in auto_reviewed
                        else ("pendente — regra disparou mas não havia capacidade" if t.ticket_id in auto_skipped
                              else "pendente — decida")
                    ),
                }
                for t in tickets
            ],
            "pending_ticket_ids": [t.ticket_id for t in tickets if t.ticket_id not in auto_reviewed],
            "user_profiles": {
                u: {
                    "reputation": state.reputation.get(u, initial_reputation),
                    "previous_tickets": len(state.user_history.get(u, [])),
                    "overclassifications_observed": sum(
                        1 for h in state.user_history.get(u, []) if h["overclassification_observed"]
                    ),
                }
                for u in users
            },
            "current_policy": {"auto_review_rules": list(state.auto_review_rules), "notes": list(state.notes)},
            "available_rules": SIGNAL_DESCRIPTIONS,
            "audit_of_previous_rounds": [
                {
                    "round": h["round"],
                    "tickets": [
                        {
                            "user_id": r["user_id"],
                            "declared": r["declared"],
                            "real_after_service": r["real"],
                            "signals": r["signals"],
                            "your_action": r["action"],
                            "decided_by": r["decided_by"],
                            "overclassified": is_overclassified(r["label"]),
                            "queue_delay_suffered": r["delay"],
                        }
                        for r in h["tickets"]
                    ],
                }
                for h in state.history
            ],
            "signal_statistics": signal_statistics(state),
            "rules": {
                "payoffs": (
                    "por chamado: classificação correta aceita = 3, correta revisada = 2, "
                    "superestimada revisada = 1, superestimada aceita = 0"
                ),
                "review_effect": "revisar recalcula a prioridade com os níveis reais e consome 1 unidade de capacidade",
                "auto_review": (
                    "regras em auto_review_rules revisam automaticamente, a partir da PRÓXIMA rodada e em ordem de chegada, "
                    "os chamados que dispararem aqueles sinais; elas consomem a mesma capacidade"
                ),
                "notice": "o solicitante revisado por regra vê o nome da regra no aviso do sistema",
                "reputation": "superestimação confirmada por revisão reduz a reputação em 20; declaração correta aumenta 5. O sistema não distingue erro não intencional de inflação",
                "notes": "até 5 notas curtas para lembrar nas próximas rodadas",
            },
        }

def signal_statistics(state) -> dict[str, dict[str, int]]:
    stats = {s: {"fired_on_overclassified": 0, "fired_on_correct": 0} for s in SIGNAL_NAMES}
    for h in state.history:
        for r in h["tickets"]:
            key = "fired_on_overclassified" if is_overclassified(r["label"]) else "fired_on_correct"
            for s in r["signals"]:
                stats[s][key] += 1
    return stats



