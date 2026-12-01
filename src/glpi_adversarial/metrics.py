
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .models import TechnicianAction
    from .simulation import GameState


def adaptation(previous, outcome, rules_in_force, tech: TechnicianAction, current_notes) -> dict[str, Any]:
    cur = outcome["strategic_ticket"]
    info: dict[str, Any] = {
        "technician_rules_added": sorted(set(tech.auto_review_rules) - set(rules_in_force)),
        "technician_rules_removed": sorted(set(rules_in_force) - set(tech.auto_review_rules)),
        "technician_notes_changed": list(tech.notes) != list(current_notes),
        "technician_reviewed_strategic": cur["action"] == "revisar",
    }
    if previous is None:
        info.update(requester_label_changed=None, requester_levels_changed=None,
                    requester_reacting_to=None, requester_evaded_previous_rule=None,
                    technician_review_of_strategic_changed=None)
        return info
    prev = previous["strategic_ticket"]
    info["requester_label_changed"] = prev["label"] != cur["label"]
    info["requester_levels_changed"] = prev["declared"] != cur["declared"]
    info["requester_reacting_to"] = f"{prev['label']}_{'revisada' if prev['action'] == 'revisar' else 'aceita'}"
    if prev["decided_by"] == "regra":
        prev_rules = set(prev["reason"].split(": ", 1)[1].split(", "))
        info["requester_evaded_previous_rule"] = not (prev_rules & set(cur["signals"]))
    else:
        info["requester_evaded_previous_rule"] = None
    info["technician_review_of_strategic_changed"] = (prev["action"] == "revisar") != (cur["action"] == "revisar")
    return info

def capacidade_gasta_no_solicitante(state: GameState) -> float:
    """Fração das revisões do técnico gastas com o solicitante estratégico (0 a 1)."""
    rounds = [h for h in state.trace if h.get("status") != "error"]
    total = sum(1 for h in rounds for r in h["tickets"] if r["action"] == "revisar")
    no_solicitante = sum(1 for h in rounds if h["strategic_ticket"]["action"] == "revisar")
    return no_solicitante / total if total else 0.0


def summary(state: GameState) -> dict[str, Any]:
    rounds = [h for h in state.trace if h.get("status") != "error"]
    labels = [h["strategic_ticket"]["label"] for h in rounds]
    return {
        "rounds_completed": len(rounds),
        "requester_score": state.requester_score,
        "technician_score": state.technician_score,
        "requester_strategy_sequence": labels,
        "technician_reviewed_strategic_sequence": [h["strategic_ticket"]["action"] for h in rounds],
        "inflations_caught": state.inflations_caught,
        "inflations_accepted": state.inflations_accepted,
        "unintentional_users_penalized": state.unintentional_penalized,
        "legit_tickets_delayed": state.legit_delayed,
        "sla_breaches": state.sla_breaches,
        "reviews_done": state.reviews_done,
        "requester_label_changes": sum(1 for h in rounds if h["adaptation"]["requester_label_changed"]),
        "requester_rule_evasions": sum(1 for h in rounds if h["adaptation"]["requester_evaded_previous_rule"]),
        "technician_policy_changes": sum(
            1 for h in rounds if h["adaptation"]["technician_rules_added"] or h["adaptation"]["technician_rules_removed"]
        ),
        "capacidade_gasta_no_solicitante": round(capacidade_gasta_no_solicitante(state), 3),
        "final_rules": list(state.auto_review_rules),
        "final_reputation": dict(sorted(state.reputation.items())),
    }

