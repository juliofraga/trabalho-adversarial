from dotenv import load_dotenv

from glpi_adversarial.agents import AgnoGroqDecisionMaker

load_dotenv()

agents = AgnoGroqDecisionMaker()

ticket_id = "INC-001"

# O solicitante classifica um chamado.
requester = agents.decide_request({
    "round": 1,
    "ticket_id": ticket_id,
    "actual_situation": (
        "Não consigo acessar o sistema de gestão de pessoas. "
        "A página fica carregando indefinidamente e preciso do sistema para trabalhar."
    ),
    "previous_results": [],
    "system_notices": [],
})

print("\nSOLICITANTE:")
print(requester)

# O técnico avalia a classificação apresentada pelo solicitante.
technician = agents.decide_review({
    "round": 1,
    "pending_ticket_ids": [ticket_id],
    "review_capacity_left": 1,
    "pending_tickets": [{
        "ticket_id": ticket_id,
        "declared_urgency": requester.urgency,
        "declared_impact": requester.impact,
        "description": requester.description,
        "requester_rationale": requester.rationale,
        "signals": [],
    }],
    "active_auto_review_rules": [],
    "previous_audit": [],
})

print("\nTÉCNICO:")
print(technician)
