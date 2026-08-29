"""Audit schema + audit-trail persistence cho Lab 27 (Human-in-the-Loop).

AuditEntry là bản ghi bất biến trả lời 6 câu hỏi:
    Khi nào? Agent nào? Đề xuất gì? Confidence bao nhiêu? Ai review? Quyết định gì?
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

AUDIT_LOG_PATH = Path(__file__).parent / "audit_log.json"


class AuditEntry(BaseModel):
    """Một dòng trong audit trail."""

    # --- 6 field bắt buộc theo đề bài ---
    timestamp: str
    agent_id: str
    action: str
    confidence: float = Field(ge=0.0, le=1.0)
    reviewer_id: str
    decision: str

    # --- field mở rộng, giúp truy vết đầy đủ hơn ---
    customer_id: Optional[str] = None
    reasoning: Optional[str] = None
    original_action: Optional[str] = None  # action gốc trước khi human Edit
    action_amount: Optional[float] = None
    executed: bool = False
    route: Optional[str] = None  # auto_execute | policy_override | low_confidence

    @staticmethod
    def now() -> str:
        return datetime.now().isoformat(timespec="seconds")


def load_audit_log(path: Path | str = AUDIT_LOG_PATH) -> list[dict]:
    """Đọc toàn bộ audit trail. File hỏng/không tồn tại -> trả về list rỗng."""
    path = Path(path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def append_audit_entry(entry: AuditEntry, path: Path | str = AUDIT_LOG_PATH) -> AuditEntry:
    """Append-only: đọc lịch sử cũ -> thêm entry mới -> ghi lại cả danh sách.

    Tuyệt đối KHÔNG ghi đè entry cũ (xem 'Lỗi thường gặp' trong đề bài).
    """
    path = Path(path)
    entries = load_audit_log(path)
    entries.append(entry.model_dump())
    path.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    return entry
