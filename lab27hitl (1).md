# 1. Thuật ngữ cần biết

BẢN ĐỒ LAB

Đọc trước khi bắt đầu
120 phút
Trung cấp

Xây dựng một LangGraph workflow cho bài toán đánh giá churn risk của khách hàng, kết hợp agent reasoning, confidence routing, hard policy rules, human approval bằng Streamlit và audit logging.

Bài này đang nói về điều gì?

Thiết kế persistent state cho LangGraph bằng TypedDict

Thiết kế audit schema bằng Pydantic

Xây dựng agent reasoning node với action, confidence score và reasoning

Kết hợp confidence routing với hard policy rules

Dùng interrupt_before và MemorySaver để triển khai Human-in-the-Loop

Xây dựng giao diện Approve, Reject và Edit bằng Streamlit

Ghi lại quyết định của agent và con người vào audit trail

Customer data -> Agent reasoning -> Proposed action + confidence score
Hard rules và confidence routing -> Auto-execute hoặc chuyển sang human review
LangGraph interrupt -> Streamlit approval interface -> Approve, Reject hoặc Edit
Resume graph -> Execute/abort action -> Audit log

Buổi Lab diễn ra như thế nào?

20 phút
Cá nhân
State và Audit Schema

Định nghĩa GraphState và AuditEntry để lưu trạng thái workflow và dữ liệu audit.

25 phút
Cá nhân
Agent Reasoning và Routing

Xây dựng node đánh giá khách hàng, confidence score và conditional routing kết hợp hard rules.

25 phút
Cá nhân
Compile Graph với Interrupts

Sử dụng MemorySaver và interrupt_before để dừng workflow trước hành động high-risk.

30 phút
Cá nhân
Streamlit Human Approval

Xây dựng giao diện cho human operator xem, Approve, Reject hoặc Edit pending action.

20 phút
Cá nhân
Audit Log và kiểm tra

Ghi lại quyết định vào audit trail và kiểm tra toàn bộ luồng Human-in-the-Loop.

Kết thúc bài, bạn có gì?
Xây dựng được LangGraph workflow có persistent state
Agent đưa ra proposed action, reasoning và confidence score
Workflow áp dụng hard policy rules và confidence routing
High-risk action bị dừng để chờ human approval
Human operator có thể Approve, Reject hoặc Edit action qua Streamlit
Mọi quyết định được lưu vào audit trail

Chưa cần lo

Không cần xây một hệ thống ngân hàng hoàn chỉnh. Trọng tâm của Lab là hiểu đúng luồng Human-in-the-Loop: agent đề xuất, policy quyết định route, graph tạm dừng khi cần và con người đưa ra quyết định cuối cùng trước hành động rủi ro cao.

Thuật ngữ gốc | Bản chất khái niệm | Minh hoạ trực quan
--- | --- | ---
Human-in-the-Loop (HITL) | Kiến trúc trong đó AI không được tự thực hiện mọi hành động mà phải chuyển một số quyết định cho con người kiểm tra trước khi tiếp tục. | Agent đề xuất tăng hạn mức tín dụng nhưng workflow dừng lại để nhân viên ngân hàng Approve hoặc Reject.
LangGraph | Framework xây workflow dạng graph cho agent, cho phép quản lý state, routing, checkpoint và tạm dừng/resume execution. | Customer data đi qua các node đánh giá -> routing -> human review -> execution.
GraphState | Trạng thái dùng chung được truyền qua các node trong graph và lưu thông tin cần thiết của workflow. | Lưu customer_id, proposed_action, confidence_score, reasoning, human_decision.
TypedDict | Cách khai báo cấu trúc dictionary có kiểu dữ liệu rõ ràng trong Python. | Dùng để mô tả chính xác các field tồn tại trong GraphState.
AuditEntry | Schema đại diện cho một bản ghi audit để biết agent đã đề xuất gì, confidence bao nhiêu và con người quyết định thế nào. | Một record có timestamp, agent_id, action, confidence, reviewer_id, decision.
Confidence Score | Điểm thể hiện mức độ tự tin của agent đối với quyết định của mình, thường nằm từ 0.0 đến 1.0. | 0.92 có thể auto-execute low-risk action, còn 0.72 phải human review.
Confidence Routing | Cơ chế dùng confidence score để quyết định workflow đi sang nhánh nào. | Confidence >= 0.85 và action low-risk -> auto execute.
Hard Rule | Quy tắc cứng có độ ưu tiên cao hơn confidence của agent. | increase_credit_limit luôn phải human review dù confidence là 0.99.
Policy Override | Trường hợp policy cưỡng chế route, không cho confidence của agent quyết định. | Action tăng hạn mức luôn đi tới high-risk path.
MemorySaver | Checkpointer của LangGraph dùng để lưu state để workflow có thể tạm dừng và tiếp tục sau đó. | Graph dừng trước high-risk action nhưng customer data không bị mất khi chờ người review.
interrupt_before | Cấu hình yêu cầu LangGraph dừng trước khi chạy một node cụ thể. | interrupt_before=["execute_high_risk_action"] dừng graph trước khi hành động nguy hiểm được thực thi.
Pending State | Trạng thái workflow đang tạm dừng để chờ quyết định từ bên ngoài. | Streamlit lấy pending state và hiển thị proposed action cho reviewer.
Audit Trail | Nhật ký bất biến hoặc có thể kiểm toán về các quyết định và hành động đã diễn ra trong workflow. | Ghi agent đề xuất gì, confidence bao nhiêu, ai review và quyết định cuối cùng là gì.
Approve | Human reviewer đồng ý với proposed action và cho workflow tiếp tục. | Cho phép thực hiện increase_credit_limit.
Reject | Human reviewer từ chối proposed action và yêu cầu workflow hủy hành động. | Không thực hiện thay đổi hạn mức tín dụng.
Edit | Human reviewer sửa proposed action trước khi workflow tiếp tục. | Agent đề xuất tăng 50 triệu, reviewer sửa thành tăng 20 triệu rồi approve.

---

# 2. Mục tiêu & đầu ra

Bạn hoàn thành khi xây dựng được một LangGraph workflow đánh giá rủi ro khách hàng rời bỏ (churn risk) và xử lý hành động bằng cơ chế Human-in-the-Loop.

Workflow cần thực hiện được toàn bộ luồng:

```
Customer Data
|
v
Agent Reasoning
|
| proposed_action
| confidence_score
| reasoning
v
Confidence Routing + Hard Rules
|
+-----------------------------+
| |
| Low-risk | High-risk / cần review
v v
Auto Execute Interrupt Graph
|
v
Streamlit Review
/ | \
Approve Reject Edit
| | |
+--------+--------+
|
v
Resume Graph
|
v
Audit Log
```

Đầu ra cần có:

Một GraphState lưu:

customer_id
proposed_action
confidence_score
reasoning
human_decision

Một Pydantic AuditEntry có:

timestamp
agent_id
action
confidence
reviewer_id
decision

Một node:

```
evaluate_customer(state)
```

đánh giá khách hàng và trả về:

proposed_action

confidence_score

reasoning

Một conditional edge function:

```
route_action(state)
```

thực hiện:

Policy Override.

Auto-Execute.

Escalate/Suggest.

LangGraph được compile với:

```
MemorySaver()
interrupt_before=["execute_high_risk_action"]
```

Một Streamlit approval interface cho phép:

Approve.
Reject.
Edit.

Một audit trail ghi lại quyết định của agent và human reviewer.

---

# 3. Chuẩn bị

Liệt kê công cụ, dữ liệu và điều kiện tối thiểu.

Python

Yêu cầu:

```
Python 3.10+
```

Thư viện

Cài các thư viện:

```
pip install langgraph langchain streamlit pydantic
```

Các thư viện chính:

```
langgraph
langchain
streamlit
pydantic
```

Cấu trúc project gợi ý

```
day27-hitl/
├── app.py
├── graph.py
├── models.py
├── audit_log.json
└── requirements.txt
```

Trong đó:

```
graph.py
```

chứa:

GraphState.
Agent nodes.
Routing.
Graph compilation.

```
models.py
```

chứa:

AuditEntry.

```
app.py
```

chứa:

Streamlit UI.
Human approval logic.
Resume graph logic.

```
audit_log.json
```

chứa:

Audit trail.

---

# 4. Thực hành

## Bước 1 - Định nghĩa State và Audit Schema

Graph cần một persistent state để giữ proposed action của agent trong khi chờ human approval.

Tạo một GraphState sử dụng TypedDict.

State bao gồm các key:

```
customer_id
proposed_action
confidence_score
reasoning
human_decision
```

Ví dụ:

```python
from typing import TypedDict

class GraphState(TypedDict):
    customer_id: str
    proposed_action: str
    confidence_score: float
    reasoning: str
    human_decision: str | None
```

GraphState cần tồn tại xuyên suốt workflow.

Ví dụ:

```
Agent đề xuất action
|
v
GraphState
|
| graph tạm dừng
v
Human Review
|
| cập nhật decision
v
GraphState
```

Tiếp theo, định nghĩa một Pydantic BaseModel có tên:

```
AuditEntry
```

bao gồm:

```
timestamp
agent_id
action
confidence
reviewer_id
decision
```

Ví dụ:

```python
from pydantic import BaseModel

class AuditEntry(BaseModel):
    timestamp: str
    agent_id: str
    action: str
    confidence: float
    reviewer_id: str
    decision: str
```

Mục tiêu của audit schema là lưu lại đầy đủ:

```
Agent nào đưa ra quyết định?
Hành động được đề xuất là gì?
Confidence bao nhiêu?
Ai review?
Human quyết định gì?
Thời điểm nào?
```

## Bước 2 - Implement Agent Reasoning Node

Giả lập một agent đánh giá:

```
Total Operating Income (TOI)
```

và:

```
churn probability
```

của khách hàng.

Tạo một node function:

```
evaluate_customer(state)
```

Ví dụ:

```python
def evaluate_customer(state: GraphState):
    ...
```

Có thể:

Hardcode một mock LLM output.
Hoặc sử dụng một prompt cơ bản để generate mock output.

Agent cần đề xuất một action.

Action có thể là:

```
send_email
```

cho trường hợp:

```
low-risk
```

hoặc:

```
increase_credit_limit
```

cho trường hợp:

```
high-risk
```

Node phải output một:

```
confidence_score
```

trong khoảng:

```
0.0 -> 1.0
```

Ví dụ output:

```json
{
    "proposed_action": "send_email",
    "confidence_score": 0.92,
    "reasoning": "Customer has moderate churn probability and no high-risk financial action is required."
}
```

Hoặc:

```json
{
    "proposed_action": "increase_credit_limit",
    "confidence_score": 0.96,
    "reasoning": "Customer has high churn probability and increasing the credit limit may improve retention."
}
```

Lưu ý:

```
confidence_score cao KHÔNG có nghĩa là agent được phép bypass policy.
```

Hard policy rule ở bước tiếp theo có quyền override confidence.

## Bước 3 - Implement Confidence Routing và Hard Rules

Tạo một conditional edge function:

```
route_action(state)
```

để xác định bước tiếp theo dựa trên output của agent.

Ví dụ:

```python
def route_action(state: GraphState):
    ...
```

Routing phải thực hiện ba rule.

### Rule 1 - Policy Override

Nếu action là:

```
increase_credit_limit
```

thì route thẳng đến:

```
execute_high_risk_action
```

bất kể:

```
confidence_score
```

là bao nhiêu.

Ví dụ:

```
action = increase_credit_limit
confidence = 0.99
```

vẫn phải:

```
Human Review
```

Không được auto-execute.

Luồng:

```
increase_credit_limit
|
| hard policy rule
v
execute_high_risk_action
|
| interrupt_before
v
Human Review
```

### Rule 2 - Auto-Execute

Nếu:

```
confidence_score >= 0.85
```

và action là:

```
low-risk
```

thì route đến:

```
execute_low_risk_action
```

Ví dụ:

```
action = send_email
confidence_score = 0.91
```

thì:

```
Auto Execute
```

### Rule 3 - Escalate/Suggest

Nếu:

```
confidence_score < 0.85
```

thì route đến:

```
execute_high_risk_action
```

để ép buộc human review.

Ví dụ:

```
action = send_email
confidence_score = 0.82
```

mặc dù action là low-risk nhưng confidence thấp hơn threshold nên:

```
Human Review
```

Tóm tắt routing:

```
proposed_action
|
v
+-------------------------+
| increase_credit_limit ? |
+-------------------------+
| YES | NO
v v
High Risk confidence >= 0.85 ?
|
+------+------+
| |
YES NO
| |
v v
Low Risk High Risk
```

## Bước 4 - Compile Graph với Interrupts

Đây là phần lõi của HITL architecture.

Bạn phải pause graph trước khi bất kỳ destructive action hoặc high-risk action nào diễn ra.

Khởi tạo:

```
MemorySaver()
```

checkpointer.

Import:

```python
from langgraph.checkpoint.memory import MemorySaver
```

Khởi tạo:

```python
memory = MemorySaver()
```

Điều này là bắt buộc.

Nếu không có persistent checkpoint, graph có thể mất customer data trong khi chờ con người review.

Build state graph và kết nối các node.

Các node có thể gồm:

```
evaluate_customer
execute_low_risk_action
execute_high_risk_action
```

Sau đó compile graph:

```python
from langgraph.checkpoint.memory import MemorySaver

memory = MemorySaver()

graph = builder.compile(
    checkpointer=memory,
    interrupt_before=["execute_high_risk_action"]
)
```

Điểm quan trọng:

```
interrupt_before=["execute_high_risk_action"]
```

có nghĩa là:

```
Graph KHÔNG chạy execute_high_risk_action ngay.

Graph dừng TRƯỚC node đó.
```

Luồng:

```
evaluate_customer
|
v
route_action
|
v
execute_high_risk_action
X
|
| INTERRUPT BEFORE
v
Human Review
```

State phải vẫn tồn tại trong lúc graph đang tạm dừng.

## Bước 5 - Xây dựng Streamlit Approval Interface

Tạo một front-end dashboard nơi human operator review các pending actions.

Tạo:

```
app.py
```

Setup một Streamlit app.

Ví dụ chạy:

```
streamlit run app.py
```

Khởi tạo compiled graph trong:

```
session_state
```

để graph không bị tạo lại không cần thiết mỗi lần Streamlit rerun.

Sử dụng:

```
graph.get_state(config)
```

để lấy pending state hiện tại.

Trích xuất:

```
proposed_action
confidence_score
reasoning
```

Render một Action Card trong Streamlit.

Ví dụ thông tin:

```
Customer ID: CUST001

Proposed Action:
increase_credit_limit

Confidence:
0.91

Reasoning:
Customer has high churn probability...
```

Thêm ba button:

```
Approve
Reject
Edit
```

Approve

Human operator đồng ý với action.

Ví dụ:

```
human_decision = "approve"
```

Reject

Human operator từ chối action.

Ví dụ:

```
human_decision = "reject"
```

Edit

Human operator chỉnh sửa proposed action trước khi tiếp tục.

Ví dụ:

```
Agent:
increase_credit_limit = 50,000,000

Human Edit:
increase_credit_limit = 20,000,000
```

Khi một button được click, trigger:

```python
graph.update_state(
    config,
    {"human_decision": decision}
)
```

Sau đó invoke graph lại:

```python
graph.invoke(None, config)
```

để resume execution.

Luồng:

```
Graph interrupted
|
v
Streamlit UI
|
+-------- Approve
|
+-------- Reject
|
+-------- Edit
|
v
graph.update_state(...)
|
v
graph.invoke(None, config)
|
v
Resume Graph
```

## Bước 6 - Ghi Audit Log

Chỉnh sửa node:

```
execute_high_risk_action
```

để kiểm tra:

```
state["human_decision"]
```

Nếu decision là:

```
Approve
```

thì:

```
execute action
```

Ví dụ:

```
increase_credit_limit
```

được phép thực hiện.

Nếu decision là:

```
Reject
```

thì:

```
abort action
```

Không thực hiện proposed action.

Nếu decision là:

```
Edit
```

thì thực hiện action sau khi đã được human operator chỉnh sửa.

Trong tất cả các trường hợp, khởi tạo một:

```
AuditEntry
```

và append vào một file JSON cục bộ.

Ví dụ:

```json
{
    "timestamp": "2026-08-29T09:00:00",
    "agent_id": "churn-risk-agent",
    "action": "increase_credit_limit",
    "confidence": 0.94,
    "reviewer_id": "operator_01",
    "decision": "approve"
}
```

File:

```
audit_log.json
```

có thể có dạng:

```json
[
    {
        "timestamp": "2026-08-29T09:00:00",
        "agent_id": "churn-risk-agent",
        "action": "increase_credit_limit",
        "confidence": 0.94,
        "reviewer_id": "operator_01",
        "decision": "approve"
    }
]
```

Mục tiêu:

```
Mọi quyết định quan trọng phải truy vết được.
```

Trong production, có thể ghi log vào:

```
PostgreSQL append-only database
```

để tăng độ tin cậy và khả năng kiểm toán.

## Reflection Questions

### Câu 1

Ở Bước 4, chúng ta đã dùng:

```
interrupt_before=["execute_high_risk_action"]
```

Nếu mục tiêu của bạn là để con người rewrite một customer retention email vừa được generate trước khi nó di chuyển đến một routing node, bạn sẽ dùng:

```
interrupt_before
```

hay:

```
interrupt_after
```

Tại sao?

### Câu 2

Giả sử Streamlit UI của bạn hiện đang ép human phải review:

```
500 actions send_email mỗi ngày
```

vì confidence của agent bị kẹt ở:

```
0.82
```

ngay dưới threshold:

```
0.85
```

Hãy thay đổi cụ thể về UI/UX hoặc architecture nào bạn có thể thực hiện để ngăn chặn:

```
Alert Fatigue
```

(Hội chứng mệt mỏi vì cảnh báo)?

### Câu 3

Bạn nhận thấy agent thường xuyên tự báo confidence là:

```
0.95
```

khi đề xuất:

```
increase_credit_limit
```

nhưng nó lại thường xuyên sai về thu nhập thực tế của khách hàng.

Tại sao việc chỉ phụ thuộc vào sự tự đánh giá confidence của LLM lại nguy hiểm?

Và làm thế nào bạn có thể calibrate điểm số này trước bước routing?

---

# 5. Kiểm tra kết quả

Nêu cách tự kiểm tra và lỗi thường gặp.

## Kiểm tra State

Đảm bảo GraphState có:

```
customer_id
proposed_action
confidence_score
reasoning
human_decision
```

Kiểm tra:

- [ ] State tồn tại xuyên suốt graph
- [ ] State không mất khi graph bị interrupt
- [ ] human_decision có thể được cập nhật từ Streamlit

## Kiểm tra Agent Reasoning

Chạy một customer input.

Đảm bảo agent output:

- [ ] proposed_action
- [ ] confidence_score
- [ ] reasoning

và:

```
0.0 <= confidence_score <= 1.0
```

## Kiểm tra Hard Rule

Test:

```
proposed_action = increase_credit_limit
confidence_score = 0.99
```

Kết quả bắt buộc:

```
Human Review
```

Không được:

```
Auto Execute
```

## Kiểm tra Auto-Execute

Test:

```
proposed_action = send_email
confidence_score = 0.90
```

Kết quả:

```
execute_low_risk_action
```

## Kiểm tra Escalation

Test:

```
proposed_action = send_email
confidence_score = 0.82
```

Kết quả:

```
Human Review
```

## Kiểm tra Interrupt

Đảm bảo graph compile với:

```python
graph = builder.compile(
    checkpointer=memory,
    interrupt_before=["execute_high_risk_action"]
)
```

Khi route tới high-risk action:

- [ ] execute_high_risk_action chưa được chạy
- [ ] graph ở pending state
- [ ] state vẫn còn dữ liệu customer

## Kiểm tra Streamlit

Streamlit UI phải hiển thị:

- [ ] proposed_action
- [ ] confidence_score
- [ ] reasoning
- [ ] Approve
- [ ] Reject
- [ ] Edit

Test Approve:

```
Approve
|
v
update_state
|
v
resume graph
|
v
execute action
```

Test Reject:

```
Reject
|
v
update_state
|
v
resume graph
|
v
abort action
```

## Kiểm tra Audit Log

Sau mỗi human decision, audit_log.json phải có entry mới.

Entry phải chứa:

```
timestamp
agent_id
action
confidence
reviewer_id
decision
```

Đảm bảo:

- [ ] Approve được log
- [ ] Reject được log
- [ ] Edit được log
- [ ] Không overwrite audit history cũ

## Lỗi thường gặp

**Graph mất state sau khi interrupt**

Kiểm tra có dùng:

```
MemorySaver()
```

và truyền vào:

```
checkpointer=memory
```

hay chưa.

**High-risk action chạy trước khi human review**

Kiểm tra:

```
interrupt_before=["execute_high_risk_action"]
```

không phải interrupt sau khi action đã được thực hiện.

**Hard rule bị confidence override**

Sai:

```
confidence = 0.99
-> auto execute increase_credit_limit
```

Đúng:

```
increase_credit_limit
-> luôn human review
```

Hard policy phải được kiểm tra trước confidence threshold.

**Streamlit bấm button nhưng graph không tiếp tục**

Kiểm tra:

```python
graph.update_state(config, ...)
```

và sau đó:

```python
graph.invoke(None, config)
```

để resume graph.

**Pending state không lấy được**

Kiểm tra:

```
graph.get_state(config)
```

và config phải dùng cùng thread_id với lần invoke trước đó.

**Audit log bị ghi đè**

Không ghi một object mới đè lên toàn bộ lịch sử.

Cần:

Đọc audit entries hiện có.
Append AuditEntry mới.
Ghi lại danh sách.

Trong production nên dùng append-only database.

---

# 6. Nộp bài

Hình thức: cá nhân.

Artefact cần nộp:

Link repository GitHub cá nhân chứa bài làm Lab 27.

Repository cần có tối thiểu:

```
GraphState
AuditEntry
evaluate_customer
route_action
execute_low_risk_action
execute_high_risk_action
MemorySaver
interrupt_before
Streamlit approval interface
audit log
```

README cần mô tả:

Cách cài dependency.
Cách chạy LangGraph workflow.
Cách chạy Streamlit UI.
Confidence threshold đang sử dụng.
Hard policy rule.
Cách Approve, Reject và Edit.
Audit log được lưu ở đâu.

Ví dụ chạy:

```
pip install -r requirements.txt
streamlit run app.py
```

Repository không nên chứa:

```
API key
Access token
Password
Private key
.env chứa credential thật
```

Ví dụ link nộp:

```
https://github.com/<YOUR_USERNAME>/Day27-HITL
```

Góp ý cho buổi Lab

Không bắt buộc và không ảnh hưởng việc nộp bài. Giảng viên chỉ xem phản hồi ẩn danh.

Nộp bài và đánh giá Lab

Dán link GitHub, Drive hoặc LMS của bài đã nộp. Điểm và nhận xét sẽ không hiển thị tại đây.

Lớp: Khoá 4 (K4)
