"""Session memory management for the Certification Exam Assistant.

Tracks both:
1. Chat message history (for multi-turn LangChain context).
2. Structured session profile fields (Student ID, selected certification,
   exam code, preferred date/time/mode, voucher status, and Demo Booking ID)
   so the assistant avoids asking the student to repeat information.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class SessionContext:
    """Structured session facts remembered across turns."""

    student_id: str | None = None
    selected_certification: str | None = None
    exam_code: str | None = None
    preferred_date: str | None = None
    preferred_time: str | None = None
    examination_mode: str | None = None
    voucher_code: str | None = None
    voucher_status: str | None = None
    booking_id: str | None = None
    pending_action: dict | None = None

    def to_summary_text(self) -> str:
        """Format remembered fields into a compact context block for the LLM."""
        known = {
            "Student ID": self.student_id,
            "Selected Certification": self.selected_certification,
            "Exam Code": self.exam_code,
            "Preferred Date": self.preferred_date,
            "Preferred Time": self.preferred_time,
            "Examination Mode": self.examination_mode,
            "Voucher Code": self.voucher_code,
            "Voucher Status": self.voucher_status,
            "Demo Booking ID": self.booking_id,
        }
        lines = [f"- {label}: {val}" for label, val in known.items() if val]
        if not lines:
            return "No session details captured yet."
        return "\n".join(lines)

    def to_dict(self) -> dict:
        """Return a JSON-serializable dictionary of the session context."""
        return asdict(self)


@dataclass
class ConversationMemory:
    """Holds chat messages and structured session context for one session."""

    messages: list[dict[str, str]] = field(default_factory=list)
    context: SessionContext = field(default_factory=SessionContext)

    def add_message(self, role: str, content: str) -> None:
        """Append a 'user' or 'assistant' message to the conversation history."""
        self.messages.append({"role": role, "content": content})

    def update_from_tool_result(self, tool_name: str, result: dict) -> None:
        """Automatically extract and remember key facts from tool outputs."""
        if not isinstance(result, dict):
            return

        if tool_name in {"lookup_certification_code", "get_exam_details_and_fee"} and result.get("ok"):
            self.context.selected_certification = result.get("exam_name") or self.context.selected_certification
            self.context.exam_code = result.get("exam_code") or self.context.exam_code

        elif tool_name == "assist_with_voucher":
            if result.get("voucher_code"):
                self.context.voucher_code = result["voucher_code"]
                self.context.voucher_status = result.get("status")
            if result.get("checked_exam_code"):
                self.context.exam_code = result["checked_exam_code"]

        elif tool_name == "check_exam_schedule_availability" and result.get("ok"):
            self.context.exam_code = result.get("exam_code") or self.context.exam_code
            self.context.preferred_date = result.get("preferred_date") or self.context.preferred_date
            mode = result.get("mode")
            if mode and mode != "All":
                self.context.examination_mode = mode

        elif tool_name == "book_certification_exam" and result.get("ok"):
            summary = result.get("booking_summary") or {}
            self.context.student_id = summary.get("student_id") or self.context.student_id
            self.context.selected_certification = summary.get("exam_name") or self.context.selected_certification
            self.context.exam_code = summary.get("exam_code") or self.context.exam_code
            self.context.preferred_date = summary.get("slot_date") or self.context.preferred_date
            self.context.preferred_time = summary.get("slot_time") or self.context.preferred_time
            self.context.examination_mode = summary.get("examination_mode") or self.context.examination_mode
            voucher = summary.get("voucher_code")
            if voucher and voucher != "None":
                self.context.voucher_code = voucher

            if result.get("status") == "CONFIRMATION_REQUIRED":
                self.context.pending_action = {
                    "type": "book",
                    "summary": summary,
                }
            elif result.get("status") == "SIMULATED_BOOKING_CREATED":
                self.context.booking_id = result.get("demo_booking_id")
                self.context.pending_action = None

        elif tool_name == "manage_exam_booking" and result.get("ok"):
            if result.get("status") == "CONFIRMATION_REQUIRED":
                self.context.pending_action = {
                    "type": "manage",
                    "summary": result.get("summary"),
                }
            elif result.get("status") in {
                "SIMULATED_BOOKING_RESCHEDULED",
                "SIMULATED_BOOKING_CANCELLED",
            }:
                self.context.booking_id = result.get("demo_booking_id") or self.context.booking_id
                self.context.pending_action = None

    def reset(self) -> None:
        """Clear all chat messages and remembered session fields."""
        self.messages.clear()
        self.context = SessionContext()
