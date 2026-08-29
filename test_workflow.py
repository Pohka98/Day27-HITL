"""Kiem tra ket qua theo muc 5 cua de bai (chay: python test_workflow.py).

Bao phu: hard rule, auto-execute, escalation, interrupt, approve/reject/edit, audit log.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import models
from graph import (
    CONFIDENCE_THRESHOLD,
    build_graph,
    route_action,
    start_workflow,
    submit_human_decision,
)

PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    (PASSED if ok else FAILED).append(name)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  -> {detail}" if detail else ""))


def run() -> None:
    # Audit log tam thoi de khong lam ban file that
    tmp = Path(tempfile.mkdtemp()) / "audit_log.json"
    models.AUDIT_LOG_PATH = tmp
    import graph as graph_module

    original_append = graph_module.append_audit_entry
    graph_module.append_audit_entry = lambda entry: original_append(entry, tmp)

    # ---- 1. State ----
    g, _ = build_graph()
    cfg = start_workflow(g, "CUST001", "t-state")
    values = g.get_state(cfg).values
    required = {"customer_id", "proposed_action", "confidence_score", "reasoning", "human_decision"}
    check("GraphState co du 5 key bat buoc", required <= set(values), sorted(required - set(values)))

    # ---- 2. Agent reasoning ----
    conf = values["confidence_score"]
    check("confidence_score trong [0.0, 1.0]", 0.0 <= conf <= 1.0, f"conf={conf}")
    check("Agent tra ve reasoning khong rong", bool(values["reasoning"]))

    # ---- 3. Hard rule: increase_credit_limit + confidence 0.99 -> human review ----
    hard = route_action({"proposed_action": "increase_credit_limit", "confidence_score": 0.99})
    check("Hard rule: increase_credit_limit @0.99 -> execute_high_risk_action",
          hard == "execute_high_risk_action", hard)

    # ---- 4. Auto-execute: send_email @0.90 ----
    auto = route_action({"proposed_action": "send_email", "confidence_score": 0.90})
    check("Auto-execute: send_email @0.90 -> execute_low_risk_action",
          auto == "execute_low_risk_action", auto)

    # ---- 5. Escalation: send_email @0.82 ----
    esc = route_action({"proposed_action": "send_email", "confidence_score": 0.82})
    check("Escalation: send_email @0.82 -> execute_high_risk_action",
          esc == "execute_high_risk_action", esc)
    check(f"Threshold dung {CONFIDENCE_THRESHOLD}", CONFIDENCE_THRESHOLD == 0.85)

    # ---- 6. Interrupt: graph dung truoc high-risk node, state con nguyen ----
    snap = g.get_state(cfg)
    check("Graph pending truoc execute_high_risk_action",
          snap.next == ("execute_high_risk_action",), str(snap.next))
    check("High-risk action CHUA duoc thuc thi", not snap.values.get("executed"))
    check("Customer data khong mat khi interrupt", snap.values["customer_id"] == "CUST001")

    # ---- 7. Approve ----
    g1, _ = build_graph()
    c1 = start_workflow(g1, "CUST001", "t-approve")
    v1 = submit_human_decision(g1, c1, "approve", "operator_01")
    check("Approve -> resume va thuc thi action", v1.get("executed") is True, v1.get("execution_result"))

    # ---- 8. Reject ----
    g2, _ = build_graph()
    c2 = start_workflow(g2, "CUST001", "t-reject")
    v2 = submit_human_decision(g2, c2, "reject", "operator_02")
    check("Reject -> resume va abort action", v2.get("executed") is False, v2.get("execution_result"))

    # ---- 9. Edit ----
    g3, _ = build_graph()
    c3 = start_workflow(g3, "CUST001", "t-edit")
    v3 = submit_human_decision(
        g3, c3, "edit", "operator_03",
        edited_action="increase_credit_limit", edited_amount=20_000_000,
    )
    check("Edit -> thuc thi voi so tien da sua",
          v3.get("executed") is True and v3.get("action_amount") == 20_000_000,
          f"amount={v3.get('action_amount')}")
    check("Edit luu lai action goc cua agent", v3.get("original_action") == "increase_credit_limit")

    # ---- 10. Auto-execute end-to-end ----
    g4, _ = build_graph()
    c4 = start_workflow(g4, "CUST002", "t-auto")
    s4 = g4.get_state(c4)
    check("CUST002 auto execute, khong can human", not s4.next and s4.values.get("executed") is True)

    # ---- 11. Escalate end-to-end (low-risk nhung confidence thap) ----
    g5, _ = build_graph()
    c5 = start_workflow(g5, "CUST003", "t-esc")
    s5 = g5.get_state(c5)
    check("CUST003 (conf 0.82) bi escalate cho human",
          s5.next == ("execute_high_risk_action",), str(s5.next))

    # ---- 12. Audit log ----
    entries = json.loads(tmp.read_text(encoding="utf-8"))
    decisions = [e["decision"] for e in entries]
    check("Audit log ghi approve", "approve" in decisions)
    check("Audit log ghi reject", "reject" in decisions)
    check("Audit log ghi edit", "edit" in decisions)
    check("Audit log ghi auto_approved", "auto_approved" in decisions)
    check("Audit log append-only, khong ghi de", len(entries) >= 4, f"{len(entries)} entries")
    fields = {"timestamp", "agent_id", "action", "confidence", "reviewer_id", "decision"}
    check("Moi entry co du 6 field bat buoc", all(fields <= set(e) for e in entries))

    graph_module.append_audit_entry = original_append
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        raise SystemExit(1)


if __name__ == "__main__":
    run()
