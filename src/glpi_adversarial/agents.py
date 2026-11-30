from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

from .signals import SIGNAL_NAMES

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
