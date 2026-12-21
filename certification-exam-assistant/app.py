"""Streamlit chatbot interface for the Certification Exam Assistant.

Run with:
    streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

import database as db
from agent import CertificationExamAgent
from config import DEMO_NOTICE, OPENAI_API_KEY, OPENAI_MODEL, has_valid_api_key
from memory import ConversationMemory

WELCOME_MESSAGE = (
    "Welcome! I am your **Certification Exam Enquiry, Voucher Assistance & Exam Booking Agent**.\n\n"
    "I can help you:\n"
    "- Look up official certification exam codes (e.g., AWS, Azure, Google Cloud, CompTIA)\n"
    "- Check exam duration, question format, passing references, and demonstration fees\n"
    "- Validate sample examination vouchers and explain redemption steps\n"
    "- Check simulated schedule slots (`Online` / `Test Centre`)\n"
    "- Guide you through simulated exam booking, rescheduling, or cancellation with confirmation\n\n"
    "*Note: All fees, vouchers, slots, and bookings shown here are simulated demonstration data.*"
)

QUICK_ACTIONS: list[tuple[str, str]] = [
    (
        "Find Certification Exam Code",
        "Find the certification exam code for AWS Solutions Architect Associate.",
    ),
    (
        "Check Exam Details",
        "Show me the exam details, duration, and demonstration fee for SAA-C03.",
    ),
    (
        "Validate Voucher",
        "Can I check available demonstration vouchers or validate voucher AWS50-DEMO for SAA-C03?",
    ),
    (
        "Check Available Slots",
        "Check simulated Online exam slots for SAA-C03 on 2026-12-22.",
    ),
    (
        "Book Examination",
        "I want to book the SAA-C03 exam online on 2026-12-22 at 10:00 AM.",
    ),
    (
        "Reschedule/Cancel Examination",
        "I would like to reschedule or cancel an existing simulated booking.",
    ),
]


def _init_session_state() -> None:
    """Initialize SQLite DB and Streamlit session state variables."""
    db.init_db()
    if "memory" not in st.session_state:
        st.session_state.memory = ConversationMemory()
    if "last_tool_calls" not in st.session_state:
        st.session_state.last_tool_calls = []
    if "status_banner" not in st.session_state:
        st.session_state.status_banner = None
    if "custom_api_key" not in st.session_state:
        st.session_state.custom_api_key = ""
    if "selected_model" not in st.session_state:
        st.session_state.selected_model = OPENAI_MODEL


def _reset_conversation() -> None:
    """Clear conversation history, remembered session context, and banners."""
    st.session_state.memory.reset()
    st.session_state.last_tool_calls = []
    st.session_state.status_banner = ("info", "Conversation and session memory have been reset.")


def _get_effective_api_key() -> str:
    return (st.session_state.custom_api_key or OPENAI_API_KEY).strip()


def _handle_user_turn(prompt_text: str) -> None:
    """Send a message to the LangChain agent and update UI state."""
    api_key = _get_effective_api_key()
    if not has_valid_api_key(api_key):
        st.session_state.status_banner = (
            "error",
            "OpenAI API key is not configured. Add OPENAI_API_KEY to `.env` or enter it in the sidebar.",
        )
        return

    try:
        agent = CertificationExamAgent(
            model_name=st.session_state.selected_model,
            api_key=api_key,
        )
        with st.spinner("Thinking and invoking tools..."):
            result = agent.chat(prompt_text, st.session_state.memory)

        st.session_state.last_tool_calls = result.get("tool_calls", [])
        st.session_state.status_banner = None

        for call in st.session_state.last_tool_calls:
            output = call.get("output", {})
            if isinstance(output, dict):
                status = output.get("status")
                if status == "SIMULATED_BOOKING_CREATED":
                    st.session_state.status_banner = (
                        "success",
                        f"Simulated booking created! Demo Booking ID: {output.get('demo_booking_id')}",
                    )
                elif status in {"SIMULATED_BOOKING_RESCHEDULED", "SIMULATED_BOOKING_CANCELLED"}:
                    st.session_state.status_banner = ("success", output.get("message", "Request updated."))
                elif output.get("ok") is False and output.get("error"):
                    st.session_state.status_banner = ("warning", output["error"])
    except Exception as exc:
        st.session_state.status_banner = ("error", f"Agent error: {exc}")


def _render_sidebar() -> None:
    """Render configuration, session memory viewer, and reset controls."""
    with st.sidebar:
        st.header("Session & Settings")

        st.text_input(
            "OpenAI Model",
            key="selected_model",
            help="Configurable via OPENAI_MODEL in .env (default: gpt-4o-mini).",
        )

        if has_valid_api_key(OPENAI_API_KEY):
            st.success("OpenAI API key loaded from environment (.env).")
        else:
            st.text_input(
                "Session OpenAI API Key",
                type="password",
                key="custom_api_key",
                help="Stored only in this browser session memory; never written to disk.",
            )
            if not has_valid_api_key(_get_effective_api_key()):
                st.warning("Enter an OpenAI API key or configure `.env` to chat.")

        st.divider()
        st.subheader("Remembered Session Context")
        ctx = st.session_state.memory.context
        st.markdown(ctx.to_summary_text())

        st.divider()
        if st.button("Reset Conversation", use_container_width=True, type="secondary"):
            _reset_conversation()
            st.rerun()

        st.caption(DEMO_NOTICE)


def _render_pending_confirmation_card() -> None:
    """Display an explicit confirmation summary card when a booking/change awaits approval."""
    pending = st.session_state.memory.context.pending_action
    if not pending:
        return

    summary = pending.get("summary") or {}
    action_type = pending.get("type", "action")
    title = "Booking Summary — Confirmation Required" if action_type == "book" else "Modify Booking — Confirmation Required"

    with st.container(border=True):
        st.subheader(title)
        for key, value in summary.items():
            label = key.replace("_", " ").title()
            st.write(f"**{label}:** {value}")
        st.info("Please confirm before submitting this simulated request.")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Confirm Simulated Request", type="primary", use_container_width=True):
                _handle_user_turn("Confirm, please proceed with the simulated request.")
                st.rerun()
        with col2:
            if st.button("Do Not Proceed", use_container_width=True):
                st.session_state.memory.context.pending_action = None
                _handle_user_turn("Cancel this request and do not submit it.")
                st.rerun()


def main() -> None:
    st.set_page_config(
        page_title="Certification Exam Assistant",
        page_icon="🎓",
        layout="wide",
    )
    _init_session_state()
    _render_sidebar()

    st.title("🎓 Intelligent Certification Exam Assistant")
    st.caption(
        "AI-powered Certification Exam Enquiry, Voucher Assistance & Simulated Booking Agent "
        "(LangChain + OpenAI + Streamlit + SQLite)"
    )

    # Quick Action Buttons
    st.markdown("**Quick Actions**")
    cols = st.columns(3)
    for idx, (label, prompt_text) in enumerate(QUICK_ACTIONS):
        with cols[idx % 3]:
            if st.button(label, key=f"qa_{idx}", use_container_width=True):
                _handle_user_turn(prompt_text)
                st.rerun()

    # Status / Error / Success Banner
    banner = st.session_state.status_banner
    if banner:
        kind, msg = banner
        if kind == "success":
            st.success(msg)
        elif kind == "warning":
            st.warning(msg)
        elif kind == "error":
            st.error(msg)
        else:
            st.info(msg)

    # Welcome message + Chat history
    with st.chat_message("assistant"):
        st.markdown(WELCOME_MESSAGE)

    for message in st.session_state.memory.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # Human-in-the-loop confirmation card if awaiting user approval
    _render_pending_confirmation_card()

    # Optional expandable tool trace for viva / demonstration clarity
    if st.session_state.last_tool_calls:
        with st.expander("Last Turn Tool Calls (Demonstration Trace)", expanded=False):
            for call in st.session_state.last_tool_calls:
                st.markdown(f"**Tool:** `{call.get('tool')}`")
                st.json(call.get("output"))

    # Chat input
    user_input = st.chat_input("Ask about exam codes, fees, vouchers, slots, or bookings...")
    if user_input:
        _handle_user_turn(user_input)
        st.rerun()


if __name__ == "__main__":
    main()
