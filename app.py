"""Streamlit Human-in-the-Loop approval interface cho Lab 27.

Chay:  streamlit run app.py
"""

from __future__ import annotations

import uuid

import pandas as pd
import streamlit as st

from graph import (
    CONFIDENCE_THRESHOLD,
    CUSTOMERS,
    HIGH_RISK_ACTIONS,
    build_graph,
    describe_route,
    start_workflow,
    submit_human_decision,
    thread_config,
)
from models import AUDIT_LOG_PATH, load_audit_log

st.set_page_config(page_title="Day 27 - HITL Churn Risk", page_icon="🛡️", layout="wide")


# --------------------------------------------------------------------------
# Graph phải sống sót qua mỗi lần Streamlit rerun -> giữ trong session_state
# --------------------------------------------------------------------------
if "graph" not in st.session_state:
    st.session_state.graph, st.session_state.memory = build_graph()
if "thread_id" not in st.session_state:
    st.session_state.thread_id = None

graph = st.session_state.graph


# --------------------------------------------------------------------------
# Sidebar - chọn khách hàng, chạy workflow
# --------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Điều khiển")
    reviewer_id = st.text_input("Reviewer ID", value="operator_01")
    customer_id = st.selectbox(
        "Khách hàng",
        list(CUSTOMERS),
        format_func=lambda cid: f"{cid} - {CUSTOMERS[cid]['name']}",
    )

    profile = CUSTOMERS[customer_id]
    st.caption("Hồ sơ khách hàng")
    st.json(
        {
            "TOI (VND/nam)": f"{profile['toi']:,}",
            "Churn probability": profile["churn_probability"],
            "Tenure (thang)": profile["tenure_months"],
            "Credit limit hien tai": f"{profile['current_credit_limit']:,}",
        },
        expanded=True,
    )

    if st.button("▶️ Chạy workflow", type="primary", width="stretch"):
        st.session_state.thread_id = f"{customer_id}-{uuid.uuid4().hex[:8]}"
        st.session_state.edit_mode = False  # reset form Edit con dang mo tu case truoc
        start_workflow(graph, customer_id, st.session_state.thread_id)
        st.rerun()

    st.divider()
    st.caption(
        f"Confidence threshold: **{CONFIDENCE_THRESHOLD}**  \n"
        f"Hard rule: `{', '.join(sorted(HIGH_RISK_ACTIONS))}` luôn phải human review."
    )


st.title("🛡️ Churn Risk Agent - Human-in-the-Loop")

if not st.session_state.thread_id:
    st.info("Chọn một khách hàng ở sidebar rồi bấm **Chạy workflow** để bắt đầu.")
    st.stop()

config = thread_config(st.session_state.thread_id)
snapshot = graph.get_state(config)
state = snapshot.values
pending = "execute_high_risk_action" in (snapshot.next or ())


# --------------------------------------------------------------------------
# Action card
# --------------------------------------------------------------------------
st.subheader("Đề xuất của agent")
c1, c2, c3 = st.columns(3)
c1.metric("Customer ID", state.get("customer_id", "-"))
c2.metric("Proposed action", state.get("proposed_action", "-"))
c3.metric(
    "Confidence",
    f"{state.get('confidence_score', 0):.2f}",
    delta=f"{state.get('confidence_score', 0) - CONFIDENCE_THRESHOLD:+.2f} vs threshold",
)

amount = state.get("action_amount") or 0
if amount:
    st.write(f"**Số tiền đề xuất:** {amount:,.0f} VND")
st.write("**Reasoning:**")
st.info(state.get("reasoning", "-"))

route = describe_route(state)
route_label = {
    "policy_override": "🚧 Policy override - hard rule ép human review (bỏ qua confidence)",
    "auto_execute": "✅ Auto-execute - low risk và confidence >= threshold",
    "low_confidence_escalation": "⚠️ Escalate - confidence dưới threshold nên phải human review",
}[route]
st.caption(f"Routing: {route_label}")

st.divider()


# --------------------------------------------------------------------------
# Human review khi graph đang pending (interrupt_before)
# --------------------------------------------------------------------------
if pending:
    st.warning("⏸️ Graph đã DỪNG trước `execute_high_risk_action`. Chờ quyết định của bạn.")

    b1, b2, b3 = st.columns(3)
    if b1.button("✅ Approve", type="primary", width="stretch"):
        submit_human_decision(graph, config, "approve", reviewer_id)
        st.rerun()
    if b2.button("❌ Reject", width="stretch"):
        submit_human_decision(graph, config, "reject", reviewer_id)
        st.rerun()
    edit_mode = b3.button("✏️ Edit", width="stretch")
    if edit_mode:
        st.session_state.edit_mode = True

    if st.session_state.get("edit_mode"):
        with st.form("edit_form"):
            st.write("Chỉnh sửa proposed action trước khi thực thi")
            new_action = st.text_input("Action", value=state.get("proposed_action", ""))
            new_amount = st.number_input(
                "Số tiền (VND)", value=float(amount), step=1_000_000.0, min_value=0.0
            )
            if st.form_submit_button("💾 Lưu & thực thi", type="primary"):
                submit_human_decision(
                    graph, config, "edit", reviewer_id,
                    edited_action=new_action, edited_amount=new_amount,
                )
                st.session_state.edit_mode = False
                st.rerun()
else:
    result = state.get("execution_result", "")
    decision = state.get("human_decision")
    if state.get("executed"):
        st.success(f"✔️ {result}")
    else:
        st.error(f"⛔ {result}" if result else "Workflow chưa chạy.")
    if decision:
        st.caption(f"Human decision: **{decision}** bởi `{state.get('reviewer_id')}`")
    if state.get("original_action"):
        st.caption(f"Action gốc của agent: `{state['original_action']}` (đã bị human chỉnh sửa)")

with st.expander("🔎 Raw GraphState", expanded=False):
    st.json({k: v for k, v in state.items() if k != "customer_profile"})


# --------------------------------------------------------------------------
# Audit trail
# --------------------------------------------------------------------------
st.divider()
st.subheader("📋 Audit trail")
entries = load_audit_log()
if entries:
    df = pd.DataFrame(entries)
    cols = [c for c in ["timestamp", "agent_id", "customer_id", "action",
                        "confidence", "reviewer_id", "decision", "executed", "route"]
            if c in df.columns]
    st.dataframe(df[cols].iloc[::-1], width="stretch", hide_index=True)
    st.caption(f"{len(entries)} bản ghi - lưu tại `{AUDIT_LOG_PATH.name}` (append-only)")
else:
    st.caption("Chưa có bản ghi audit nào.")
