import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from models import AuditEntry


AUDIT_LOG_PATH = Path(__file__).with_name("audit_log.json")
CONFIDENCE_THRESHOLD = 0.85
HIGH_RISK_ACTION = "increase_credit_limit"


class GraphState(TypedDict, total=False):
    customer_id: str
    proposed_action: str
    confidence_score: float
    reasoning: str
    human_decision: str | None
    reviewer_id: str
    edited_action: str | None
    execution_status: str


def _append_audit_entry(state: GraphState, action: str, decision: str) -> None:
    entry = AuditEntry(
        timestamp=datetime.now(timezone.utc).isoformat(),
        action=action,
        confidence=state["confidence_score"],
        reviewer_id=state.get("reviewer_id", "system"),
        decision=decision,
    )
    try:
        entries = json.loads(AUDIT_LOG_PATH.read_text(encoding="utf-8"))
        if not isinstance(entries, list):
            entries = []
    except (FileNotFoundError, json.JSONDecodeError):
        entries = []
    entries.append(entry.model_dump(mode="json"))
    AUDIT_LOG_PATH.write_text(json.dumps(entries, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")


def evaluate_customer(state: GraphState) -> GraphState:
    """Deterministic mock reasoning makes the lab runnable without an LLM key."""
    customer_id = state["customer_id"].upper()
    if "HIGH" in customer_id:
        return {
            "proposed_action": HIGH_RISK_ACTION,
            "confidence_score": 0.96,
            "reasoning": "High churn risk suggests a credit-limit intervention for retention.",
            "human_decision": None,
        }
    if "LOW_CONF" in customer_id:
        return {
            "proposed_action": "send_email",
            "confidence_score": 0.82,
            "reasoning": "Churn signals are inconclusive, so the retention email needs review.",
            "human_decision": None,
        }
    return {
        "proposed_action": "send_email",
        "confidence_score": 0.92,
        "reasoning": "Moderate churn risk can be addressed with a retention email.",
        "human_decision": None,
    }


def route_action(state: GraphState) -> Literal["execute_low_risk_action", "execute_high_risk_action"]:
    # Policy override always runs before confidence-based routing.
    if state["proposed_action"] == HIGH_RISK_ACTION:
        return "execute_high_risk_action"
    if state["confidence_score"] >= CONFIDENCE_THRESHOLD:
        return "execute_low_risk_action"
    return "execute_high_risk_action"


def execute_low_risk_action(state: GraphState) -> GraphState:
    _append_audit_entry(state, state["proposed_action"], "auto_execute")
    return {"execution_status": f"Executed automatically: {state['proposed_action']}"}


def execute_high_risk_action(state: GraphState) -> GraphState:
    decision = state.get("human_decision")
    action = state.get("edited_action") or state["proposed_action"]
    if decision not in {"approve", "reject", "edit"}:
        raise ValueError("A human decision is required before a high-risk action can run.")
    if decision == "reject":
        _append_audit_entry(state, action, decision)
        return {"execution_status": f"Aborted by reviewer: {action}"}
    _append_audit_entry(state, action, decision)
    return {"execution_status": f"Executed after human {decision}: {action}"}


def build_graph():
    builder = StateGraph(GraphState)
    builder.add_node("evaluate_customer", evaluate_customer)
    builder.add_node("execute_low_risk_action", execute_low_risk_action)
    builder.add_node("execute_high_risk_action", execute_high_risk_action)
    builder.add_edge(START, "evaluate_customer")
    builder.add_conditional_edges("evaluate_customer", route_action)
    builder.add_edge("execute_low_risk_action", END)
    builder.add_edge("execute_high_risk_action", END)
    return builder.compile(
        checkpointer=MemorySaver(),
        interrupt_before=["execute_high_risk_action"],
    )


graph = build_graph()
