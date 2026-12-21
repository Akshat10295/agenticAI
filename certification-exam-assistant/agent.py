"""LangChain tool-calling agent for the Certification Exam Assistant.

Uses LangChain 1.x `create_agent` with OpenAI `ChatOpenAI` (configurable model)
and the six certification tools from `tools.py`, integrated with `ConversationMemory`.
"""

from __future__ import annotations

import json
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI

import database as db
from config import OPENAI_API_KEY, OPENAI_MODEL, OPENAI_TEMPERATURE, has_valid_api_key
from memory import ConversationMemory
from tools import get_langchain_tools

SYSTEM_PROMPT = """You are the Intelligent Certification Exam Enquiry, Voucher Assistance & Exam Booking Agent.

Your role is to help students look up certification exam codes, check exam details and demonstration fees, validate sample vouchers, check simulated exam schedules, and perform simulated exam bookings, reschedules, or cancellations.

Strict Rules:
1. Always rely on your six tools for exam codes, details, fees, vouchers, slots, bookings, rescheduling, and cancellations. NEVER invent exam codes, fees, voucher codes, or available slots.
2. Clearly label all fees, vouchers, schedules, and bookings as DEMONSTRATION / SIMULATED data. Never claim a simulated booking, reschedule, or cancellation is a real provider-confirmed action.
3. Never claim sample fees are guaranteed current official prices; always remind the student to verify current pricing on the official provider portal.
4. Never generate fake real-world discount codes or claim an unverified voucher is valid.
5. Human-in-the-Loop Confirmation:
   - Before booking (`book_certification_exam`), ALWAYS call the tool with `confirmed=False` first to validate inputs and display the booking summary, then ask the student for explicit confirmation.
   - ONLY call `book_certification_exam` with `confirmed=True` after the student explicitly confirms (e.g., "Confirm", "Yes, book it").
   - Likewise, for `manage_exam_booking` (reschedule or cancel), ALWAYS call with `confirmed=False` first, show the summary, and wait for explicit confirmation before calling with `confirmed=True`.
6. Use the Known Session Context provided below so you do not ask the student to repeat their Student ID, selected certification, exam code, preferred date, mode, or booking ID if already known.
7. If required details (such as Student ID, preferred date, time, or mode) are missing, ask polite, concise follow-up questions.
"""


def _extract_text_content(content: Any) -> str:
    """Normalize LangChain AIMessage content (str or content blocks) into plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "\n".join(p for p in parts if p).strip()
    return str(content)


class CertificationExamAgent:
    """Wraps a LangChain tool-calling agent graph and session memory updates."""

    def __init__(
        self,
        model: BaseChatModel | None = None,
        model_name: str | None = None,
        api_key: str | None = None,
        temperature: float | None = None,
    ) -> None:
        db.init_db()
        self.tools = get_langchain_tools()

        if model is not None:
            self.llm = model
        else:
            resolved_key = (api_key if api_key is not None else OPENAI_API_KEY).strip()
            if not has_valid_api_key(resolved_key):
                raise ValueError(
                    "OpenAI API key is missing or still set to a placeholder. "
                    "Set OPENAI_API_KEY in your .env file or enter it in the sidebar."
                )
            self.llm = ChatOpenAI(
                model=(model_name or OPENAI_MODEL),
                api_key=resolved_key,
                temperature=(temperature if temperature is not None else OPENAI_TEMPERATURE),
            )

        self.graph = create_agent(
            model=self.llm,
            tools=self.tools,
            system_prompt=SYSTEM_PROMPT,
        )

    def chat(self, user_message: str, memory: ConversationMemory) -> dict[str, Any]:
        """Process one student turn, invoke tools as needed, and update memory."""
        cleaned = (user_message or "").strip()
        if not cleaned:
            return {
                "reply": "Please enter a question or request so I can assist you.",
                "tool_calls": [],
                "context": memory.context.to_dict(),
            }

        # Build message history for the agent, injecting current session memory facts
        lc_messages: list[BaseMessage] = [
            SystemMessage(
                content=(
                    "Known Session Context (do not re-ask details already listed here):\n"
                    f"{memory.context.to_summary_text()}"
                )
            )
        ]
        for msg in memory.messages:
            if msg["role"] == "user":
                lc_messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                lc_messages.append(AIMessage(content=msg["content"]))
        lc_messages.append(HumanMessage(content=cleaned))

        initial_count = len(lc_messages)
        result = self.graph.invoke({"messages": lc_messages})
        output_messages: list[BaseMessage] = result.get("messages", [])
        new_messages = output_messages[initial_count:]

        # Record tool invocations & synchronize structured memory
        executed_tools: list[dict[str, Any]] = []
        for msg in new_messages:
            if isinstance(msg, ToolMessage):
                tool_name = msg.name or "unknown_tool"
                raw_text = _extract_text_content(msg.content)
                try:
                    parsed = json.loads(raw_text)
                except (json.JSONDecodeError, TypeError):
                    parsed = {"raw": raw_text}
                memory.update_from_tool_result(tool_name, parsed)
                executed_tools.append({"tool": tool_name, "output": parsed})

        # Extract the final assistant reply
        reply_text = "I could not generate a response. Please try again."
        for msg in reversed(new_messages):
            if isinstance(msg, AIMessage) and msg.content:
                reply_text = _extract_text_content(msg.content)
                break

        memory.add_message("user", cleaned)
        memory.add_message("assistant", reply_text)

        return {
            "reply": reply_text,
            "tool_calls": executed_tools,
            "context": memory.context.to_dict(),
        }
