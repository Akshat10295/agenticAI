"""End-to-end conversation test for CertificationExamAgent using a deterministic fake LLM.

Demonstrates a complete multi-turn student conversation matching Section 10 of prompt.txt:
1. Certification lookup (SAA-C03)
2. Exam details & demonstration fee inquiry
3. Voucher inquiry
4. Schedule availability check
5. Booking summary + human-in-the-loop confirmation -> demo booking ID
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

import database as db
from agent import CertificationExamAgent
from memory import ConversationMemory


class ScriptedToolChatModel(BaseChatModel):
    """Deterministic chat model that emits pre-scripted tool calls and responses."""

    responses: list[AIMessage]
    step: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted-tool-chat-model"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ScriptedToolChatModel":
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        reply = self.responses[self.step]
        self.step += 1
        return ChatResult(generations=[ChatGeneration(message=reply)])


def test_end_to_end_chatbot_conversation(tmp_path: Path, monkeypatch: Any) -> None:
    """Verify full multi-turn LangChain tool calling, memory tracking, and booking flow."""
    test_db = tmp_path / "e2e_test.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    db.init_db(test_db)

    scripted_llm = ScriptedToolChatModel(
        responses=[
            # Turn 1: Lookup certification code
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "lookup_certification_code",
                        "args": {"certification_name": "AWS Solutions Architect Associate"},
                        "id": "call_1",
                        "type": "tool_call",
                    }
                ],
            ),
            AIMessage(
                content=(
                    "The certification is AWS Certified Solutions Architect - Associate. "
                    "The exam code is SAA-C03. Would you like to know the examination details?"
                )
            ),
            # Turn 2: Exam details & demo fee
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "get_exam_details_and_fee",
                        "args": {"certification_or_code": "SAA-C03"},
                        "id": "call_2",
                        "type": "tool_call",
                    }
                ],
            ),
            AIMessage(
                content=(
                    "The demonstration database lists a duration of 130 minutes and a sample "
                    "demonstration fee of 150.0 USD. Please verify the current fee with AWS."
                )
            ),
            # Turn 3: Voucher inquiry
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "assist_with_voucher",
                        "args": {"voucher_code": "AWS50-DEMO", "exam_code": "SAA-C03"},
                        "id": "call_3",
                        "type": "tool_call",
                    }
                ],
            ),
            AIMessage(
                content="Sample voucher AWS50-DEMO is valid for SAA-C03 (50% demonstration discount)."
            ),
            # Turn 4: Check schedule slots
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "check_exam_schedule_availability",
                        "args": {
                            "exam_code": "SAA-C03",
                            "preferred_date": "2026-12-22",
                            "examination_mode": "Online",
                        },
                        "id": "call_4",
                        "type": "tool_call",
                    }
                ],
            ),
            AIMessage(
                content=(
                    "Simulated Online slots available on 2026-12-22 for SAA-C03: "
                    "10:00 AM and 02:00 PM. Which slot would you like?"
                )
            ),
            # Turn 5: Prepare booking summary (confirmed=False)
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "book_certification_exam",
                        "args": {
                            "student_id": "STU-101",
                            "exam_code": "SAA-C03",
                            "preferred_date": "2026-12-22",
                            "preferred_time": "10:00 AM",
                            "examination_mode": "Online",
                            "voucher_code": "AWS50-DEMO",
                            "confirmed": False,
                        },
                        "id": "call_5",
                        "type": "tool_call",
                    }
                ],
            ),
            AIMessage(
                content="Here is your booking summary. Please confirm before I submit the simulated booking request."
            ),
            # Turn 6: Confirmed booking (confirmed=True)
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "book_certification_exam",
                        "args": {
                            "student_id": "STU-101",
                            "exam_code": "SAA-C03",
                            "preferred_date": "2026-12-22",
                            "preferred_time": "10:00 AM",
                            "examination_mode": "Online",
                            "voucher_code": "AWS50-DEMO",
                            "confirmed": True,
                        },
                        "id": "call_6",
                        "type": "tool_call",
                    }
                ],
            ),
            AIMessage(
                content="Your demonstration booking request has been created. Please note this is a simulated booking."
            ),
        ]
    )

    agent = CertificationExamAgent(model=scripted_llm)
    memory = ConversationMemory()

    r1 = agent.chat("I want to take the AWS Solutions Architect Associate certification.", memory)
    assert "SAA-C03" in r1["reply"]
    assert memory.context.exam_code == "SAA-C03"

    r2 = agent.chat("Yes, tell me the fee and duration.", memory)
    assert "130 minutes" in r2["reply"]

    r3 = agent.chat("Can I use voucher AWS50-DEMO?", memory)
    assert memory.context.voucher_code == "AWS50-DEMO"
    assert memory.context.voucher_status == "VALID_DEMO_VOUCHER"

    r4 = agent.chat("I want to book my examination on 22 December 2026 online.", memory)
    assert memory.context.preferred_date == "2026-12-22"
    assert memory.context.examination_mode == "Online"

    r5 = agent.chat("10 AM, my student ID is STU-101.", memory)
    assert memory.context.pending_action is not None
    assert memory.context.booking_id is None

    r6 = agent.chat("Confirm.", memory)
    assert memory.context.booking_id is not None
    assert memory.context.booking_id.startswith("DEMO-BK-")
    assert memory.context.pending_action is None
    assert len(memory.messages) == 12
