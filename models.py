from pydantic import BaseModel, Field


class AuditEntry(BaseModel):
    """One immutable record of an agent or reviewer decision."""

    timestamp: str
    agent_id: str = "churn-risk-agent"
    action: str
    confidence: float = Field(ge=0.0, le=1.0)
    reviewer_id: str
    decision: str
