import uuid

import streamlit as st

from graph import graph


st.set_page_config(page_title="Churn Risk HITL", page_icon="HITL", layout="centered")
st.title("Churn Risk Human-in-the-Loop")
st.caption("CUST_HIGH triggers the hard policy rule. CUST_LOW_CONF triggers low-confidence review.")

if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())

config = {"configurable": {"thread_id": st.session_state.thread_id}}

with st.sidebar:
    st.subheader("New review")
    if st.button("Start a new workflow"):
        st.session_state.thread_id = str(uuid.uuid4())
        st.rerun()

customer_id = st.text_input("Customer ID", value="CUST_HIGH")
if st.button("Evaluate customer", type="primary"):
    graph.invoke({"customer_id": customer_id}, config)

snapshot = graph.get_state(config)
state = snapshot.values
is_pending = bool(snapshot.next)

if state:
    st.subheader("Proposed action")
    st.write(f"**Customer:** {state.get('customer_id')}")
    st.write(f"**Action:** {state.get('proposed_action')}")
    st.write(f"**Confidence:** {state.get('confidence_score', 0.0):.0%}")
    st.write(f"**Reasoning:** {state.get('reasoning')}")

if is_pending:
    st.warning("Human review is required before this action can run.")
    reviewer_id = st.text_input("Reviewer ID", value="operator_01")
    edited_action = st.text_input("Edited action (optional)", value=state.get("proposed_action", ""))
    left, middle, right = st.columns(3)
    decision = None
    if left.button("Approve"):
        decision = "approve"
    if middle.button("Reject"):
        decision = "reject"
    if right.button("Edit and approve"):
        decision = "edit"
    if decision:
        update = {"human_decision": decision, "reviewer_id": reviewer_id}
        if decision == "edit":
            update["edited_action"] = edited_action
        graph.update_state(config, update)
        graph.invoke(None, config)
        st.rerun()
elif state.get("execution_status"):
    st.success(state["execution_status"])
