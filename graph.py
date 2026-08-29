"""LangGraph workflow danh gia churn risk voi Human-in-the-Loop.

Luong:
    evaluate_customer -> route_action -> execute_low_risk_action   (auto)
                                     -> execute_high_risk_action   (INTERRUPT -> human)
"""

from __future__ import annotations

from typing import Literal, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from models import AuditEntry, append_audit_entry

AGENT_ID = "churn-risk-agent"
CONFIDENCE_THRESHOLD = 0.85
HIGH_RISK_ACTIONS = {"increase_credit_limit"}  # hard policy: luon phai human review
LOW_RISK_ACTIONS = {"send_email"}


# --------------------------------------------------------------------------
# Bước 1 - State
# --------------------------------------------------------------------------
class GraphState(TypedDict, total=False):
    """State bền vững, đi xuyên suốt graph và sống sót khi graph bị interrupt."""

    # 5 key bắt buộc theo đề bài
    customer_id: str
    proposed_action: str
    confidence_score: float
    reasoning: str
    human_decision: str | None

    # key phụ trợ cho Edit / audit / hiển thị
    customer_profile: dict
    action_amount: float
    reviewer_id: str | None
    route: str
    executed: bool
    execution_result: str
    original_action: str | None


# --------------------------------------------------------------------------
# Mock customer data (thay cho core banking / data warehouse)
# --------------------------------------------------------------------------
CUSTOMERS: dict[str, dict] = {
    # churn cao + TOI lớn -> agent đề xuất increase_credit_limit (hard rule)
    "CUST001": {
        "customer_id": "CUST001",
        "name": "Nguyen Van A",
        "toi": 180_000_000,  # Total Operating Income (VND/nam)
        "churn_probability": 0.78,
        "tenure_months": 54,
        "current_credit_limit": 100_000_000,
    },
    # churn vừa, dữ liệu dày -> send_email, confidence cao -> auto execute
    "CUST002": {
        "customer_id": "CUST002",
        "name": "Tran Thi B",
        "toi": 65_000_000,
        "churn_probability": 0.41,
        "tenure_months": 30,
        "current_credit_limit": 40_000_000,
    },
    # khách mới, dữ liệu mỏng -> confidence thấp -> escalate dù low-risk
    "CUST003": {
        "customer_id": "CUST003",
        "name": "Le Van C",
        "toi": 22_000_000,
        "churn_probability": 0.52,
        "tenure_months": 3,
        "current_credit_limit": 15_000_000,
    },
}


def get_customer(customer_id: str) -> dict:
    return CUSTOMERS.get(
        customer_id,
        {
            "customer_id": customer_id,
            "name": "Unknown",
            "toi": 0,
            "churn_probability": 0.5,
            "tenure_months": 0,
            "current_credit_limit": 0,
        },
    )


# --------------------------------------------------------------------------
# Bước 2 - Agent reasoning node
# --------------------------------------------------------------------------
def evaluate_customer(state: GraphState) -> dict:
    """Mock LLM agent: nhìn TOI + churn probability -> đề xuất action + confidence.

    Deterministic để test lại được, output gồm proposed_action / confidence_score / reasoning.
    """
    profile = state.get("customer_profile") or get_customer(state["customer_id"])
    churn = float(profile.get("churn_probability", 0.5))
    toi = float(profile.get("toi", 0))
    tenure = int(profile.get("tenure_months", 0))

    if churn >= 0.70 and toi >= 100_000_000:
        proposed_action = "increase_credit_limit"
        amount = float(profile.get("current_credit_limit", 0)) * 0.5 or 50_000_000.0
        confidence = 0.96
        reasoning = (
            f"Churn probability cao ({churn:.2f}) tren khach hang gia tri lon "
            f"(TOI {toi:,.0f} VND, gan bo {tenure} thang). De xuat nang han muc "
            f"them {amount:,.0f} VND de giu chan khach hang."
        )
    else:
        proposed_action = "send_email"
        amount = 0.0
        # Agent kém tự tin khi lịch sử giao dịch mỏng (tenure ngắn)
        confidence = 0.91 if tenure >= 12 else 0.82
        reasoning = (
            f"Churn probability o muc trung binh ({churn:.2f}), TOI {toi:,.0f} VND. "
            f"Chi can chien dich retention email, khong can hanh dong tai chinh rui ro."
        )
        if tenure < 12:
            reasoning += f" Lich su giao dich mong ({tenure} thang) nen do tin cay thap."

    confidence = max(0.0, min(1.0, confidence))
    return {
        "customer_profile": profile,
        "proposed_action": proposed_action,
        "action_amount": amount,
        "confidence_score": confidence,
        "reasoning": reasoning,
        "human_decision": None,
        "executed": False,
    }


# --------------------------------------------------------------------------
# Bước 3 - Confidence routing + hard rules
# --------------------------------------------------------------------------
def route_action(
    state: GraphState,
) -> Literal["execute_low_risk_action", "execute_high_risk_action"]:
    """Quyết định nhánh tiếp theo.

    Rule 1 - Policy Override: action high-risk -> luôn human review (bỏ qua confidence).
    Rule 2 - Auto-Execute:    confidence >= 0.85 và action low-risk -> auto.
    Rule 3 - Escalate:        confidence < 0.85 -> human review.
    """
    action = state.get("proposed_action", "")
    confidence = float(state.get("confidence_score", 0.0))

    # Rule 1 phải kiểm tra TRƯỚC threshold, nếu không hard rule sẽ bị confidence override.
    if action in HIGH_RISK_ACTIONS:
        return "execute_high_risk_action"

    # Rule 2
    if confidence >= CONFIDENCE_THRESHOLD and action in LOW_RISK_ACTIONS:
        return "execute_low_risk_action"

    # Rule 3 (bao gồm cả action lạ không nằm trong whitelist low-risk)
    return "execute_high_risk_action"


def describe_route(state: GraphState) -> str:
    """Nhãn giải thích vì sao đi nhánh đó (dùng cho UI + audit)."""
    action = state.get("proposed_action", "")
    confidence = float(state.get("confidence_score", 0.0))
    if action in HIGH_RISK_ACTIONS:
        return "policy_override"
    if confidence >= CONFIDENCE_THRESHOLD and action in LOW_RISK_ACTIONS:
        return "auto_execute"
    return "low_confidence_escalation"


# --------------------------------------------------------------------------
# Execution nodes
# --------------------------------------------------------------------------
def execute_low_risk_action(state: GraphState) -> dict:
    """Auto-execute: không cần con người, nhưng vẫn ghi audit."""
    action = state["proposed_action"]
    result = f"AUTO-EXECUTED: {action} cho khach hang {state['customer_id']}"

    append_audit_entry(
        AuditEntry(
            timestamp=AuditEntry.now(),
            agent_id=AGENT_ID,
            action=action,
            confidence=float(state["confidence_score"]),
            reviewer_id="system",  # không có human reviewer
            decision="auto_approved",
            customer_id=state["customer_id"],
            reasoning=state.get("reasoning"),
            action_amount=state.get("action_amount"),
            executed=True,
            route="auto_execute",
        )
    )
    return {"executed": True, "execution_result": result, "route": "auto_execute"}


def execute_high_risk_action(state: GraphState) -> dict:
    """Node này CHỈ chạy sau khi graph bị interrupt và human đã quyết định.

    approve -> thực thi | reject -> hủy | edit -> thực thi action đã chỉnh sửa.
    """
    decision = (state.get("human_decision") or "pending").lower()
    action = state["proposed_action"]
    amount = float(state.get("action_amount") or 0.0)
    reviewer_id = state.get("reviewer_id") or "unknown_reviewer"
    suffix = f" ({amount:,.0f} VND)" if amount else ""

    if decision == "approve":
        executed = True
        result = f"EXECUTED sau khi human approve: {action}{suffix}"
    elif decision == "edit":
        executed = True
        result = f"EXECUTED action da duoc human chinh sua: {action}{suffix}"
    elif decision == "reject":
        executed = False
        result = f"ABORTED: human reject action {action}. Khong co thay doi nao duoc ap dung."
    else:
        # Fail-safe: không bao giờ nên xảy ra nếu interrupt_before hoạt động đúng.
        executed = False
        result = f"ABORTED: chua co human_decision cho action {action} (fail-safe)."

    append_audit_entry(
        AuditEntry(
            timestamp=AuditEntry.now(),
            agent_id=AGENT_ID,
            action=action,
            confidence=float(state["confidence_score"]),
            reviewer_id=reviewer_id,
            decision=decision,
            customer_id=state["customer_id"],
            reasoning=state.get("reasoning"),
            original_action=state.get("original_action"),
            action_amount=amount,
            executed=executed,
            route=state.get("route") or describe_route(state),
        )
    )
    return {"executed": executed, "execution_result": result}


# --------------------------------------------------------------------------
# Bước 4 - Compile graph với MemorySaver + interrupt_before
# --------------------------------------------------------------------------
def build_graph(checkpointer=None):
    """Trả về (compiled_graph, checkpointer)."""
    builder = StateGraph(GraphState)
    builder.add_node("evaluate_customer", evaluate_customer)
    builder.add_node("execute_low_risk_action", execute_low_risk_action)
    builder.add_node("execute_high_risk_action", execute_high_risk_action)

    builder.add_edge(START, "evaluate_customer")
    builder.add_conditional_edges(
        "evaluate_customer",
        route_action,
        {
            "execute_low_risk_action": "execute_low_risk_action",
            "execute_high_risk_action": "execute_high_risk_action",
        },
    )
    builder.add_edge("execute_low_risk_action", END)
    builder.add_edge("execute_high_risk_action", END)

    memory = checkpointer or MemorySaver()
    graph = builder.compile(
        checkpointer=memory,
        interrupt_before=["execute_high_risk_action"],  # DỪNG trước hành động rủi ro cao
    )
    return graph, memory


def thread_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def start_workflow(graph, customer_id: str, thread_id: str) -> dict:
    """Chạy graph tới khi kết thúc hoặc bị interrupt. Trả về config của thread."""
    config = thread_config(thread_id)
    graph.invoke({"customer_id": customer_id, "human_decision": None}, config)
    return config


def submit_human_decision(
    graph,
    config: dict,
    decision: str,
    reviewer_id: str,
    edited_action: str | None = None,
    edited_amount: float | None = None,
) -> dict:
    """Ghi quyết định của human vào state rồi resume graph."""
    snapshot = graph.get_state(config)
    update: dict = {"human_decision": decision, "reviewer_id": reviewer_id}

    if decision == "edit":
        update["original_action"] = snapshot.values.get("proposed_action")
        if edited_action:
            update["proposed_action"] = edited_action
        if edited_amount is not None:
            update["action_amount"] = float(edited_amount)

    graph.update_state(config, update)
    graph.invoke(None, config)  # resume từ đúng chỗ đã interrupt
    return graph.get_state(config).values


if __name__ == "__main__":
    # Demo CLI nhanh: chạy thử toàn bộ khách hàng mock
    for cid in CUSTOMERS:
        g, _ = build_graph()
        cfg = start_workflow(g, cid, thread_id=f"demo-{cid}")
        snap = g.get_state(cfg)
        print(f"\n=== {cid} ===")
        print("action     :", snap.values.get("proposed_action"))
        print("confidence :", snap.values.get("confidence_score"))
        print("route      :", describe_route(snap.values))
        print("next node  :", snap.next or "(ket thuc)")
        print("result     :", snap.values.get("execution_result", "-"))
