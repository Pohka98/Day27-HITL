# Day 27 - Human-in-the-Loop (HITL) với LangGraph + Streamlit

LangGraph workflow đánh giá **churn risk** của khách hàng: agent đề xuất hành động kèm
confidence score, policy quyết định route, graph **tạm dừng trước hành động rủi ro cao**
để con người Approve / Reject / Edit, và mọi quyết định đều được ghi vào audit trail.

```
Customer Data -> evaluate_customer -> route_action
                                        |            \
                          low-risk + conf>=0.85       high-risk / conf thấp
                                        |                       |
                            execute_low_risk_action     [INTERRUPT BEFORE]
                                        |                       |
                                        |               Streamlit Review
                                        |            (Approve / Reject / Edit)
                                        |                       |
                                        |            graph.update_state + invoke(None)
                                        |                       |
                                        |             execute_high_risk_action
                                        \_______________________/
                                                    |
                                              audit_log.json
```

## 1. Cài đặt

```bash
pip install -r requirements.txt
```

Yêu cầu Python 3.10+ (đã kiểm thử trên Python 3.14, langgraph 1.2, streamlit 1.60, pydantic 2.13).

## 2. Chạy LangGraph workflow (không cần UI)

```bash
python graph.py          # chạy thử 3 khách hàng mock, in ra action / confidence / route / next node
python test_workflow.py  # bộ kiểm tra theo mục "Kiểm tra kết quả" của đề bài (22 checks)
```

`python graph.py` cho kết quả:

| Customer | Action | Confidence | Route | Kết quả |
|---|---|---|---|---|
| CUST001 | `increase_credit_limit` | 0.96 | `policy_override` | dừng chờ human |
| CUST002 | `send_email` | 0.91 | `auto_execute` | tự động thực thi |
| CUST003 | `send_email` | 0.82 | `low_confidence_escalation` | dừng chờ human |

## 3. Chạy Streamlit UI

```bash
streamlit run app.py
```

Trong UI: chọn khách hàng ở sidebar → **Chạy workflow** → nếu graph bị interrupt thì
Action Card hiện `proposed_action`, `confidence_score`, `reasoning` cùng 3 nút quyết định.

## 4. Confidence threshold & Hard policy rule

- **Threshold: `0.85`** (`CONFIDENCE_THRESHOLD` trong [graph.py](graph.py)).
- **Hard rule:** `increase_credit_limit` nằm trong `HIGH_RISK_ACTIONS` → **luôn** đi tới
  `execute_high_risk_action`, kể cả khi confidence = 0.99. Hard rule được kiểm tra **trước**
  ngưỡng confidence trong `route_action()` để confidence không thể override policy.

Ba rule trong `route_action(state)`:

| Rule | Điều kiện | Đích |
|---|---|---|
| 1. Policy Override | `action in HIGH_RISK_ACTIONS` | `execute_high_risk_action` (human review) |
| 2. Auto-Execute | `confidence >= 0.85` và action low-risk | `execute_low_risk_action` |
| 3. Escalate | `confidence < 0.85` (hoặc action lạ) | `execute_high_risk_action` (human review) |

Graph được compile bằng:

```python
graph = builder.compile(
    checkpointer=MemorySaver(),
    interrupt_before=["execute_high_risk_action"],
)
```

State được `MemorySaver` giữ lại nên customer data không mất trong lúc chờ người review.

## 5. Approve / Reject / Edit

Cả ba đều đi qua `submit_human_decision()` → `graph.update_state(config, {...})` →
`graph.invoke(None, config)` để resume đúng chỗ đã interrupt.

| Nút | State ghi vào | `execute_high_risk_action` làm gì |
|---|---|---|
| ✅ Approve | `human_decision="approve"` | thực thi action |
| ❌ Reject | `human_decision="reject"` | huỷ action, không thay đổi gì |
| ✏️ Edit | `human_decision="edit"` + `proposed_action`/`action_amount` mới, giữ `original_action` | thực thi action đã chỉnh sửa |

Ví dụ Edit: agent đề xuất `increase_credit_limit = 50.000.000` → reviewer sửa còn
`20.000.000` → approve. Audit ghi cả action gốc lẫn số tiền cuối cùng.

## 6. Audit log

Lưu tại [audit_log.json](audit_log.json) (append-only: đọc lịch sử cũ → append entry mới →
ghi lại cả danh sách, không bao giờ ghi đè). Mỗi entry là một `AuditEntry` (Pydantic):

```json
{
  "timestamp": "2026-08-29T16:12:40",
  "agent_id": "churn-risk-agent",
  "action": "increase_credit_limit",
  "confidence": 0.96,
  "reviewer_id": "operator_01",
  "decision": "approve",
  "customer_id": "CUST001",
  "reasoning": "Churn probability cao (0.78)...",
  "original_action": null,
  "action_amount": 50000000.0,
  "executed": true,
  "route": "policy_override"
}
```

6 field đầu là bắt buộc theo đề bài; các field sau là phần mở rộng để truy vết đầy đủ hơn.
Nhánh auto-execute cũng được log với `reviewer_id="system"`, `decision="auto_approved"`.
Trong production nên thay bằng PostgreSQL append-only.

## 7. Cấu trúc project

```
Day27-HITL/
├── app.py             # Streamlit UI + human approval + resume graph
├── graph.py           # GraphState, evaluate_customer, route_action, execution nodes, compile
├── models.py          # AuditEntry (Pydantic) + đọc/ghi audit trail
├── test_workflow.py   # 22 checks theo mục "Kiểm tra kết quả"
├── audit_log.json     # audit trail
└── requirements.txt
```

## 8. Reflection

**Câu 1 - `interrupt_before` hay `interrupt_after` khi muốn người sửa email vừa được generate?**
Dùng `interrupt_after` trên node generate email. Nội dung email phải **đã tồn tại** trong state
thì người mới có gì để rewrite; `interrupt_before` sẽ dừng khi email còn chưa được sinh ra.
Ngược lại, với hành động phá huỷ/rủi ro cao (`increase_credit_limit`) thì bắt buộc dùng
`interrupt_before`, vì nếu dừng sau thì tiền đã bị chuyển rồi mới hỏi ý kiến.

**Câu 2 - 500 email/ngày kẹt ở confidence 0.82, chống Alert Fatigue thế nào?**
- **Risk-based threshold thay vì một ngưỡng chung:** `send_email` là hành động reversible,
  chi phí sai gần bằng 0 → hạ threshold riêng cho nó (ví dụ 0.75) và giữ 0.85+ cho hành động tài chính.
- **Batch review:** gom thành một bảng chọn nhiều dòng, Approve all / Reject selected, thay vì
  500 card phải bấm từng cái.
- **Sampling + post-hoc audit:** auto-execute toàn bộ, chỉ đẩy ngẫu nhiên 5-10% sang human review
  để đo tỉ lệ sai; nếu tỉ lệ sai thấp thì tiếp tục nới, cao thì siết lại.
- **Sửa gốc vấn đề:** confidence kẹt ở 0.82 thường là do calibration kém chứ không phải rủi ro thật —
  đo lại confidence trên dữ liệu lịch sử rồi hiệu chỉnh (xem Câu 3).
- **Ưu tiên theo giá trị:** chỉ escalate khách hàng có TOI/exposure lớn; phần đuôi giá trị nhỏ auto.

**Câu 3 - Vì sao không nên tin confidence do LLM tự báo, và calibrate thế nào?**
Self-reported confidence của LLM là một token được sinh ra theo văn phong "nghe cho tự tin",
không phải xác suất đúng thực sự. Nó **overconfident có hệ thống** và mù với chính lỗ hổng
kiến thức của mình: model có thể chắc chắn 0.95 trong khi số liệu thu nhập khách hàng nó dùng
đã sai từ đầu — 0.95 là độ tự tin về lập luận, không phải về chất lượng dữ liệu đầu vào.
Cách hiệu chỉnh trước bước routing:
- **Ground truth check:** đối chiếu TOI/thu nhập với hệ thống nguồn (core banking); dữ liệu lệch
  hoặc thiếu → phạt confidence, hoặc chặn hẳn route auto-execute.
- **Calibration từ lịch sử:** so confidence đã báo với kết quả human review trong audit trail
  (chính file `audit_log.json` này), rồi fit một hàm hiệu chỉnh (Platt scaling / isotonic
  regression) `calibrated = f(raw)` và route theo `calibrated`.
- **Tín hiệu độc lập thay vì tự đánh giá:** self-consistency (sample nhiều lần, đo mức đồng thuận),
  log-probability của model, hoặc một verifier model chấm lại.
- **Data-quality gate:** tách "độ tin cậy dữ liệu" khỏi "độ tin cậy lập luận" và lấy `min()` của hai giá trị.
Và trong mọi trường hợp, hard rule vẫn đứng trên confidence — đó là lý do
`increase_credit_limit` luôn phải qua human dù calibrate kiểu gì.
